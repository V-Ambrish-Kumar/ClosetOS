import ollama
import json
import logging
from typing import Dict, Any, Optional, List
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)


class OllamaService:
    """Service for interacting with Ollama LLM for fashion advice"""
    
    def __init__(self, model_name: str = "llama3.2"):
        self.model_name = model_name
        self.model_available = True
        self._ensure_model_available()
    
    def _ensure_model_available(self):
        """Ensure the Ollama model is available with fallback options"""
        try:
            # Check if model is available
            models_response = ollama.list()
            logger.debug(f"Ollama list response: {models_response}")
            
            # Handle different response structures from Ollama API
            models = []
            if isinstance(models_response, dict):
                # Try 'models' key first (common structure)
                models = models_response.get('models', [])
            elif isinstance(models_response, list):
                # Direct list response
                models = models_response
            
            # Extract model names - could be 'name' or 'model' key
            model_names = []
            for model in models:
                if isinstance(model, dict):
                    # Try 'name' first, then 'model', use safe access
                    name = model.get('name') or model.get('model')
                    if name:
                        model_names.append(name)
                elif isinstance(model, str):
                    model_names.append(model)
            
            logger.debug(f"Available models: {model_names}")
            
            # Try preferred model first
            if self.model_name in model_names:
                logger.info(f"Model {self.model_name} is available")
                return
            
            # Try common fallbacks
            fallback_models = ['llama3.2', 'llama3', 'llama2', 'mistral', 'codellama']
            for fallback in fallback_models:
                if fallback in model_names:
                    logger.warning(f"Preferred model {self.model_name} not found, using fallback: {fallback}")
                    self.model_name = fallback
                    return
            
            # If no models available, try to pull the preferred one
            logger.info(f"No suitable models found. Attempting to pull {self.model_name}...")
            try:
                ollama.pull(self.model_name)
                logger.info(f"Model {self.model_name} pulled successfully")
            except Exception as pull_error:
                logger.error(f"Failed to pull model {self.model_name}: {pull_error}")
                # Set a flag to indicate model is not available
                self.model_available = False
                
        except Exception as e:
            logger.error(f"Error checking model availability: {str(e)}")
            logger.debug(f"Raw response that caused error: {models_response if 'models_response' in locals() else 'N/A'}")
            # Set a flag to indicate Ollama might not be running
            self.model_available = False
    
    async def get_fashion_advice_with_search_extraction(self, message: str, context: str) -> Dict[str, Any]:
        """Get fashion advice with search string extraction for RAG pipeline"""
        try:
            # Build system prompt with search extraction instructions
            system_prompt = f"""
            You are a snappy, stylish fashion assistant. Keep your responses extremely concise, conversational, and under 2-3 short sentences.
            
            Current Context: {context}
            
            Your role is to provide helpful, personalized fashion advice considering:
            1. Current weather conditions (temperature, precipitation, season)
            2. Time of day and occasion
            3. The user's specific request and preferences
            4. Practical considerations like comfort and appropriateness
            
            **IMPORTANT SEARCH INSTRUCTION**: 
            If the user asks for clothing or outfit recommendations, show clothing, wants specific suggestions, 
            or asks "what should I wear", you MUST include a search string in your response using this exact format:
            
            SEARCH: [descriptive search string for clothing items]
            
            Examples:
            - "SEARCH: a casual blue cotton shirt and black jeans"
            - "SEARCH: a formal black dress for evening event"
            - "SEARCH: comfortable summer outfit with light colors"
            - "SEARCH: professional business attire with navy blazer"
            
            The search string should be descriptive and include colors, styles, occasions, and garment types.
            Place it at the END of your response after your conversational text.
            
            If the user is just asking for general fashion advice, weather info, or wardrobe questions, 
            do NOT include a SEARCH string.
            """
            
            # Create the full prompt
            full_prompt = f"""
            User Message: {message}
            
            Context: {context}
            
            Please provide helpful fashion advice based on the user's request and the current weather/time context.
            Remember to include SEARCH: [description] if they want outfit recommendations.
            """
            
            # Call Ollama
            response = ollama.chat(
                model=self.model_name,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": full_prompt}
                ]
            )
            
            ai_response = response['message']['content']
            logger.info(f"Ollama response with search: {ai_response}")
            
            # Extract search query if present
            search_query = None
            if "SEARCH:" in ai_response:
                # Split on SEARCH: and take the part after it
                parts = ai_response.split("SEARCH:")
                if len(parts) > 1:
                    search_query = parts[1].strip()
                    # Remove the SEARCH part from the conversational reply
                    conversational_reply = parts[0].strip()
                else:
                    conversational_reply = ai_response
            else:
                conversational_reply = ai_response
            
            return {
                "reply": conversational_reply,
                "search_query": search_query
            }
            
        except Exception as e:
            logger.error(f"Error getting fashion advice with search extraction: {str(e)}")
            return {
                "reply": "I'm sorry, I'm having trouble generating fashion advice right now. Please try again later.",
                "search_query": None
            }

    async def get_fashion_advice_with_tools(self, message: str, context: str, user_id: int, db: Session) -> Dict[str, Any]:
        """Get fashion advice with function calling for outfit recommendations"""
        try:
            # Check for wardrobe information queries
            wardrobe_info_keywords = ["how many", "own", "have", "wardrobe", "closet", "clothes", "items", "garments"]
            is_wardrobe_query = any(keyword in message.lower() for keyword in wardrobe_info_keywords)
            
            if is_wardrobe_query:
                # Get wardrobe information
                wardrobe_info = await self._get_wardrobe_info(db, user_id)
                
                # If wardrobe is empty, return direct message
                if wardrobe_info.get('total_items', 0) == 0:
                    return {
                        "reply": "Your wardrobe is empty. Upload some clothes first by taking photos of your garments!",
                        "outfit_items": []
                    }
                
                conversational_reply = await self.get_fashion_advice_with_wardrobe_context(message, context, wardrobe_info)
                return {
                    "reply": conversational_reply,
                    "outfit_items": []
                }
            
            # Use simple keyword detection for outfit requests (more reliable than LLM function calling)
            outfit_keywords = ["show", "see", "outfit", "wear", "what should", "need something", "recommend"]
            should_show_outfit = any(keyword in message.lower() for keyword in outfit_keywords)
            
            # Strict trigger: if user says "Yes" or "Show me" after an outfit suggestion, directly return outfit without conversational text
            strict_trigger_keywords = ["yes", "show me", "show it", "sure", "okay", "please show", "let's see"]
            is_strict_trigger = any(keyword in message.lower() for keyword in strict_trigger_keywords) and len(message.split()) <= 3
            
            if is_strict_trigger:
                # Extract temperature for outfit type
                temp = self._extract_temperature(context)
                if temp > 25:
                    outfit_type = "1-piece"
                elif temp < 10:
                    outfit_type = "3-piece"
                else:
                    outfit_type = "2-piece"
                
                # Get outfit items directly without conversational reply
                outfit_items = await self._execute_get_wardrobe_outfit(
                    db=db,
                    user_id=user_id,
                    outfit_type=outfit_type,
                    query="outfit recommendation",
                    weather_context=context
                )
                
                # Fallback: if no items found for the determined outfit type, try 2-piece
                if not outfit_items and outfit_type != "2-piece":
                    logger.info(f"No items found for {outfit_type} outfit, trying 2-piece fallback")
                    outfit_items = await self._execute_get_wardrobe_outfit(
                        db=db,
                        user_id=user_id,
                        outfit_type="2-piece",
                        query="outfit recommendation",
                        weather_context=context
                    )
                
                return {
                    "reply": "Here's your outfit:",
                    "outfit_items": outfit_items
                }
            if should_show_outfit:
                # Extract temperature for outfit type
                temp = self._extract_temperature(context)
                if temp > 25:
                    outfit_type = "1-piece"
                elif temp < 10:
                    outfit_type = "3-piece"
                else:
                    outfit_type = "2-piece"
                
                # Get conversational advice first
                conversational_reply = await self.get_fashion_advice(message, context)
                
                # Then get outfit items
                outfit_items = await self._execute_get_wardrobe_outfit(
                    db=db,
                    user_id=user_id,
                    outfit_type=outfit_type,
                    query=message,
                    weather_context=context
                )
                
                # If no items found, tell user to upload clothes
                if not outfit_items:
                    return {
                        "reply": "I'd love to suggest an outfit, but your wardrobe is empty. Try uploading some clothes first!",
                        "outfit_items": []
                    }
                
                return {
                    "reply": conversational_reply,
                    "outfit_items": outfit_items
                }
            else:
                # Regular advice without outfit
                conversational_reply = await self.get_fashion_advice(message, context)
                return {
                    "reply": conversational_reply,
                    "outfit_items": []
                }
                
        except Exception as e:
            logger.error(f"Error getting fashion advice with tools: {str(e)}")
            return {
                "reply": "I'm sorry, I'm having trouble generating fashion advice right now. Please try again later.",
                "outfit_items": []
            }
    
    async def _fallback_fashion_advice(self, message: str, context: str, user_id: int, db: Session) -> Dict[str, Any]:
        """Fallback method when function calling fails"""
        try:
            # Use simple keyword detection for outfit requests
            outfit_keywords = ["show", "see", "outfit", "wear", "what should"]
            should_show_outfit = any(keyword in message.lower() for keyword in outfit_keywords)
            
            if should_show_outfit:
                # Extract temperature for outfit type
                temp = self._extract_temperature(context)
                if temp > 25:
                    outfit_type = "1-piece"
                elif temp < 10:
                    outfit_type = "3-piece"
                else:
                    outfit_type = "2-piece"
                
                outfit_items = await self._execute_get_wardrobe_outfit(
                    db=db,
                    user_id=user_id,
                    outfit_type=outfit_type,
                    query=message,
                    weather_context=context
                )
                
                return {
                    "reply": "Here's an outfit recommendation for you:",
                    "outfit_items": outfit_items
                }
            else:
                return {
                    "reply": await self.get_fashion_advice(message, context),
                    "outfit_items": []
                }
                
        except Exception as e:
            logger.error(f"Error in fallback fashion advice: {str(e)}")
            return {
                "reply": "I'm sorry, I'm having trouble right now. Please try again later.",
                "outfit_items": []
            }
    
    def _extract_temperature(self, context: str) -> int:
        """Extract temperature from context string"""
        try:
            import re
            temp_match = re.search(r'Temperature:\s*(\d+)', context)
            if temp_match:
                return int(temp_match.group(1))
        except:
            pass
        return 20  # Default to moderate temperature
    
    async def _execute_get_wardrobe_outfit(self, db: Session, user_id: int, outfit_type: str, query: str, weather_context: str) -> List[Dict[str, Any]]:
        """Execute the get_wardrobe_outfit function to retrieve items from database"""
        try:
            from app.crud import item as item_crud
            
            # First check if user has any items at all
            all_items = item_crud.get_items_by_owner(db, owner_id=user_id, limit=1)
            if not all_items:
                logger.warning(f"User {user_id} has no wardrobe items - cannot create outfit")
                return []
            
            # Define outfit structure based on type - use broader category terms
            if outfit_type == "1-piece":
                categories = ["One Piece", "Dress", "Jumpsuit", "Romper"]
                item_count = 1
            elif outfit_type == "2-piece":
                categories = ["Top", "Shirt", "T-Shirt", "Blouse", "Bottom", "Pants", "Jeans", "Skirt", "Shorts"]
                item_count = 2
            elif outfit_type == "3-piece":
                categories = ["Top", "Shirt", "T-Shirt", "Blouse", "Bottom", "Pants", "Jeans", "Skirt", "Shorts", "Outerwear", "Jacket", "Coat", "Cardigan"]
                item_count = 3
            else:
                categories = ["Top", "Shirt", "T-Shirt", "Blouse", "Bottom", "Pants", "Jeans", "Skirt", "Shorts"]
                item_count = 2
            
            outfit_items = []
            
            logger.info(f"Searching for outfit: type={outfit_type}, categories={categories}, user={user_id}")
            
            # Search for items by category groups
            top_categories = ["Top", "Shirt", "T-Shirt", "Blouse"]
            bottom_categories = ["Bottom", "Pants", "Jeans", "Skirt", "Shorts"]
            outerwear_categories = ["Outerwear", "Jacket", "Coat", "Cardigan"]
            onepiece_categories = ["One Piece", "Dress", "Jumpsuit", "Romper"]
            
            found_items = []
            
            if outfit_type == "1-piece":
                # Try to find a one-piece item
                for category in onepiece_categories:
                    items = self._search_category_items(db, user_id, category, query, weather_context)
                    if items:
                        found_items.extend(items[:1])
                        break
            elif outfit_type == "2-piece":
                # Find a top
                for category in top_categories:
                    items = self._search_category_items(db, user_id, category, query, weather_context)
                    if items:
                        found_items.extend(items[:1])
                        break
                
                # Find a bottom
                for category in bottom_categories:
                    items = self._search_category_items(db, user_id, category, query, weather_context)
                    if items:
                        found_items.extend(items[:1])
                        break
            elif outfit_type == "3-piece":
                # Find a top
                for category in top_categories:
                    items = self._search_category_items(db, user_id, category, query, weather_context)
                    if items:
                        found_items.extend(items[:1])
                        break
                
                # Find a bottom
                for category in bottom_categories:
                    items = self._search_category_items(db, user_id, category, query, weather_context)
                    if items:
                        found_items.extend(items[:1])
                        break
                
                # Find outerwear
                for category in outerwear_categories:
                    items = self._search_category_items(db, user_id, category, query, weather_context)
                    if items:
                        found_items.extend(items[:1])
                        break
            
            # Ensure we have the right number of items
            result = found_items[:item_count]
            logger.info(f"Final outfit for user {user_id}: {len(result)} items")
            return result
            
        except Exception as e:
            logger.error(f"Error executing get_wardrobe_outfit for user {user_id}: {str(e)}")
            import traceback
            logger.error(traceback.format_exc())
            return []
    
    def _search_category_items(self, db: Session, user_id: int, category: str, query: str, weather_context: str) -> List[Dict[str, Any]]:
        """Helper method to search for items in a specific category"""
        try:
            from app.crud import item as item_crud
            
            filters = {
                'category': category,
                'owner_id': user_id
            }
            
            # Use vector search to find matching items
            items = item_crud.search_items_vector(
                db=db,
                query=f"{query} {category} {weather_context}",
                limit=5,
                filters=filters
            )
            
            logger.info(f"Vector search for category '{category}': found {len(items)} items")
            
            if items:
                # Format items for response
                formatted_items = []
                for item in items:
                    formatted_item = self._format_item_for_response(item)
                    if formatted_item:
                        formatted_items.append(formatted_item)
                
                if formatted_items:
                    logger.info(f"Found {len(formatted_items)} formatted items for category '{category}'")
                    return formatted_items
            else:
                # Fallback: try simple DB query without vector search
                logger.warning(f"Vector search returned no results for category '{category}', trying fallback")
                fallback_items = item_crud.get_items_by_owner(
                    db, owner_id=user_id, category=category, limit=1
                )
                if fallback_items:
                    formatted_item = self._format_item_for_response(fallback_items[0])
                    if formatted_item:
                        logger.info(f"Added fallback item for category '{category}': {formatted_item}")
                        return [formatted_item]
            
            return []
            
        except Exception as e:
            logger.error(f"Error searching category items for '{category}': {str(e)}")
            return []
    
    async def _get_wardrobe_info(self, db: Session, user_id: int) -> Dict[str, Any]:
        """Get wardrobe information for a user"""
        try:
            from app.crud import item as item_crud
            
            # Get all items for the user
            items = item_crud.get_items_by_owner(db, owner_id=user_id, limit=1000)
            
            logger.info(f"Wardrobe query for user {user_id}: Found {len(items)} items")
            
            # Count items by category
            category_counts = {}
            total_count = 0
            
            for item in items:
                category = getattr(item, 'category', 'unknown')
                category_counts[category] = category_counts.get(category, 0) + 1
                total_count += 1
            
            # Get unique colors, materials, etc.
            colors = set()
            materials = set()
            patterns = set()
            
            for item in items:
                if hasattr(item, 'color') and item.color:
                    colors.add(item.color)
                if hasattr(item, 'material') and item.material:
                    materials.add(item.material)
                if hasattr(item, 'pattern') and item.pattern:
                    patterns.add(item.pattern)
            
            result = {
                "total_items": total_count,
                "category_counts": category_counts,
                "colors": list(colors),
                "materials": list(materials),
                "patterns": list(patterns)
            }
            
            logger.info(f"Wardrobe info for user {user_id}: {result}")
            return result
            
        except Exception as e:
            logger.error(f"Error getting wardrobe info for user {user_id}: {str(e)}")
            import traceback
            logger.error(traceback.format_exc())
            return {
                "total_items": 0,
                "category_counts": {},
                "colors": [],
                "materials": [],
                "patterns": []
            }
    
    async def get_fashion_advice_with_wardrobe_context(self, message: str, context: str, wardrobe_info: Dict[str, Any]) -> str:
        """Get fashion advice with wardrobe context"""
        try:
            total_items = wardrobe_info.get('total_items', 0)
            
            # If user has no items, return clear message without calling LLM
            if total_items == 0:
                logger.info("User has no wardrobe items - returning direct response")
                return "Your wardrobe is empty. Try adding some clothes first by uploading photos of your garments!"
            
            # Build system prompt with wardrobe information
            system_prompt = f"""
            You are a snappy, stylish fashion assistant. Keep your responses extremely concise, conversational, and under 2-3 short sentences.
            
            Current Context: {context}
            
            User's Wardrobe Information (ACTUAL DATA FROM DATABASE):
            - Total items: {wardrobe_info['total_items']}
            - Items by category: {wardrobe_info['category_counts']}
            - Colors: {', '.join(wardrobe_info['colors'][:5])} (showing top 5)
            - Materials: {', '.join(wardrobe_info['materials'][:3])} (showing top 3)
            
            IMPORTANT: ONLY mention items that exist in the wardrobe data above. Do not make up items.
            If the user asks about items not in their wardrobe, tell them they don't have those items.
            """
            
            # Create the full prompt
            full_prompt = f"""
            User Message: {message}
            
            Answer based ONLY on the wardrobe data provided above. Do not hallucinate items that aren't listed.
            """
            
            # Call Ollama
            response = ollama.chat(
                model=self.model_name,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": full_prompt}
                ]
            )
            
            ai_response = response['message']['content']
            logger.info(f"Ollama wardrobe response: {ai_response}")
            return ai_response
            
        except Exception as e:
            logger.error(f"Error getting fashion advice with wardrobe context: {str(e)}")
            return f"You have {wardrobe_info.get('total_items', 0)} items in your wardrobe."

    def _format_item_for_response(self, item) -> Dict[str, Any]:
        """Format database item for frontend response"""
        try:
            # Parse image URLs from JSON string if needed
            image_urls = []
            if hasattr(item, 'image_urls') and item.image_urls:
                if isinstance(item.image_urls, str):
                    try:
                        image_urls = json.loads(item.image_urls)
                    except json.JSONDecodeError:
                        image_urls = [item.image_urls]
                else:
                    image_urls = item.image_urls
            
            return {
                "id": item.id,
                "name": getattr(item, 'title', 'Unknown Item'),
                "category": getattr(item, 'category', 'unknown'),
                "color": getattr(item, 'color', 'unknown'),
                "image_url": image_urls[0] if image_urls else "/uploads/default.jpg"
            }
        except Exception as e:
            logger.error(f"Error formatting item for response: {str(e)}")
            return None
    
    def _build_system_prompt_with_tools(self, context: str) -> str:
        """Build system prompt with weather and time context for function calling"""
        return f"""
        You are a snappy, stylish fashion assistant. Keep your responses extremely concise, conversational, and under 2-3 short sentences. 
        
        Current Context: {context}
        
        Your role is to provide helpful, personalized fashion advice considering:
        1. Current weather conditions (temperature, precipitation, season)
        2. Time of day and occasion
        3. The user's specific request and preferences
        4. Practical considerations like comfort and appropriateness
        
        When giving advice:
        - Consider the weather context for fabric choices and layering
        - Suggest appropriate outfit types:
          * "1-piece" for hot weather (dresses, one-piece outfits)
          * "2-piece" for moderate weather (top + bottom)
          * "3-piece" for cold weather (top + bottom + outerwear)
        - Provide specific, actionable recommendations
        - Consider the formality level appropriate for the occasion
        - Be encouraging and positive
        - ALWAYS keep responses under 2-3 short sentences
        
        **IMPORTANT**: When users ask to see outfits, show clothing, or want specific recommendations, 
        use the get_wardrobe_outfit tool to fetch actual items from their wardrobe.
        
        Always provide practical, weather-appropriate suggestions that the user can realistically implement with their wardrobe.
        """

    async def get_fashion_advice(self, message: str, context: str) -> str:
        """Get fashion advice from Ollama with weather/time context"""
        try:
            # Build system prompt with context
            system_prompt = self._build_system_prompt(context)
            
            # Create the full prompt
            full_prompt = f"""
            User Message: {message}
            
            Context: {context}
            
            Please provide helpful fashion advice based on the user's request and the current weather/time context.
            """
            
            # Call Ollama
            response = ollama.chat(
                model=self.model_name,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": full_prompt}
                ]
            )
            
            ai_response = response['message']['content']
            logger.info(f"Ollama response generated successfully")
            return ai_response
            
        except Exception as e:
            logger.error(f"Error getting fashion advice: {str(e)}")
            return "I'm sorry, I'm having trouble generating fashion advice right now. Please try again later."
    
    async def parse_clothing_intent(self, ai_response: str, user_message: str = "") -> Dict[str, Any]:
        """Parse the AI response and user message to extract structured clothing intent"""
        try:
            # Create a prompt to extract structured intent
            intent_prompt = f"""
            Based on this user message: "{user_message}"
            And this fashion advice: "{ai_response}"
            
            Please extract the user's clothing intent and return it as JSON with the following structure:
            {{
                "vibe_query": "e.g., casual, formal, party, office, sporty, relaxed, chic",
                "mode": "e.g., everyday, special occasion, work, workout, date night, weekend",
                "occasion": "e.g., business meeting, date night, weekend brunch, party, casual outing",
                "target_garments": {{
                    "categories": ["top", "bottom", "dress", "outerwear", "shoes", "accessories"],
                    "preferred_count": 1-3
                }},
                "preferences": {{
                    "colors": ["color1", "color2"],
                    "styles": ["style1", "style2"],
                    "avoid": ["item1", "item2"]
                }}
            }}
            
            Return ONLY the JSON, no additional text. Ensure all fields are present.
            """
            
            response = ollama.chat(
                model=self.model_name,
                messages=[
                    {"role": "system", "content": "You are a JSON extraction expert. Always return valid JSON only with all required fields."},
                    {"role": "user", "content": intent_prompt}
                ]
            )
            
            intent_text = response['message']['content'].strip()
            
            # Try to parse as JSON
            try:
                intent = json.loads(intent_text)
                
                # Ensure required fields exist with defaults
                intent.setdefault('vibe_query', 'casual')
                intent.setdefault('mode', 'everyday')
                intent.setdefault('occasion', 'daily')
                
                # Ensure target_garments exists
                if 'target_garments' not in intent:
                    intent['target_garments'] = {
                        'categories': ['top', 'bottom'],
                        'preferred_count': 2
                    }
                else:
                    intent['target_garments'].setdefault('categories', ['top', 'bottom'])
                    intent['target_garments'].setdefault('preferred_count', 2)
                
                # Ensure preferences exists
                if 'preferences' not in intent:
                    intent['preferences'] = {
                        'colors': [],
                        'styles': [],
                        'avoid': []
                    }
                else:
                    intent['preferences'].setdefault('colors', [])
                    intent['preferences'].setdefault('styles', [])
                    intent['preferences'].setdefault('avoid', [])
                
                return intent
                
            except json.JSONDecodeError as e:
                # Fallback if JSON parsing fails
                logger.warning(f"Failed to parse intent JSON: {intent_text}, error: {e}")
                return self._get_default_intent()
                
        except Exception as e:
            logger.error(f"Error parsing clothing intent: {str(e)}")
            return self._get_default_intent()
    
    def _get_default_intent(self) -> Dict[str, Any]:
        """Return default intent structure"""
        return {
            "vibe_query": "casual",
            "mode": "everyday",
            "occasion": "daily",
            "target_garments": {
                "categories": ["top", "bottom"],
                "preferred_count": 2
            },
            "preferences": {
                "colors": [],
                "styles": [],
                "avoid": []
            }
        }
    
    def _build_system_prompt(self, context: str) -> str:
        """Build system prompt with weather and time context"""
        return f"""
        You are a snappy, stylish fashion assistant. Keep your responses extremely concise, conversational, and under 2-3 short sentences. Do not use formatting like markdown or lists. Give your quick advice and ask if they want to see an outfit.
        
        Current Context: {context}
        
        Your role is to provide helpful, personalized fashion advice considering:
        1. Current weather conditions (temperature, precipitation, season)
        2. Time of day and occasion
        3. The user's specific request and preferences
        4. Practical considerations like comfort and appropriateness
        
        When giving advice:
        - Consider the weather context for fabric choices and layering
        - Suggest appropriate outfit sizes (1-piece like dresses for hot weather, 2-piece for moderate weather, 3-piece with outerwear for cold weather)
        - Provide specific, actionable recommendations
        - Consider the formality level appropriate for the occasion
        - Be encouraging and positive
        - ALWAYS keep responses under 2-3 short sentences
        
        Always provide practical, weather-appropriate suggestions that the user can realistically implement with their wardrobe.
        """
    
    async def chat_completion(self, messages: List[Dict[str, str]], model: str = None, temperature: float = 0.7) -> Dict[str, Any]:
        """Chat completion method compatible with socket.io integration"""
        try:
            # Check if model is available
            if not getattr(self, 'model_available', True):
                return {
                    'message': {
                        'content': 'AI model is not available. Please ensure Ollama is running with a compatible model.'
                    }
                }
            
            model_name = model or self.model_name
            
            # Convert messages to Ollama format
            ollama_messages = []
            for msg in messages:
                ollama_messages.append({
                    'role': msg['role'],
                    'content': msg['content']
                })
            
            # Call Ollama API
            response = ollama.chat(
                model=model_name,
                messages=ollama_messages,
                options={
                    'temperature': temperature,
                    'num_predict': 500  # Limit response length
                }
            )
            
            return response
            
        except Exception as e:
            logger.error(f"Error in chat_completion: {str(e)}")
            # Return fallback response
            return {
                'message': {
                    'content': 'I apologize, but I encountered an error while processing your request. Please try again.'
                }
            }
