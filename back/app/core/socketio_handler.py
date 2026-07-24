import socketio
from typing import Dict, Any
import json
import logging
from sqlalchemy.orm import Session
from datetime import datetime, timedelta

from app.core.database import get_db
from app.core.security import verify_token
from app.crud import user as user_crud
from app.services.ollama_service import OllamaService
from app.services.storage_service import get_storage_service, StorageService

logger = logging.getLogger(__name__)

# Create async Socket.IO server
sio = socketio.AsyncServer(
    async_mode='asgi',
    cors_allowed_origins='*',
    logger=True,
    engineio_logger=True
)

# Store connected users and their sessions
connected_users: Dict[str, Dict[str, Any]] = {}

# Session storage (in production, use Redis)
chat_sessions = {}
session_last_activity = {}


@sio.event
async def connect(sid, environ, auth):
    """Handle client connection with JWT authentication"""
    try:
        # Extract JWT token from auth
        token = auth.get('token') if auth else None
        if not token:
            logger.warning(f"Connection rejected for {sid}: No token provided")
            return False
        
        # Verify JWT token and get user
        db = next(get_db())
        try:
            payload = verify_token(token)
            if not payload:
                logger.warning(f"Connection rejected for {sid}: Invalid token")
                return False
            
            username: str = payload.get("sub")
            if username is None:
                logger.warning(f"Connection rejected for {sid}: Token missing 'sub' claim")
                return False
            
            # Try to get user by ID first (since sub contains user ID)
            try:
                user_id = int(username)
                current_user = user_crud.get_user(db, user_id=user_id)
            except (ValueError, TypeError):
                # If not an ID, try by username
                current_user = user_crud.get_user_by_username(db, username=username)
            
            if current_user is None:
                # Try by email if username fails
                current_user = user_crud.get_user_by_email(db, email=username)
            
            if current_user is None:
                logger.warning(f"Connection rejected for {sid}: User not found")
                return False
            
            # Store user session
            connected_users[sid] = {
                'user_id': current_user.id,
                'username': current_user.username,
                'email': current_user.email
            }
            
            logger.info(f"User {current_user.username} connected with sid: {sid}")
            return True
            
        finally:
            db.close()
            
    except Exception as e:
        logger.error(f"Connection error for {sid}: {str(e)}")
        return False


@sio.event
async def disconnect(sid):
    """Handle client disconnection"""
    if sid in connected_users:
        user_info = connected_users[sid]
        logger.info(f"User {user_info['username']} disconnected: {sid}")
        del connected_users[sid]
    else:
        logger.info(f"Unknown client disconnected: {sid}")
    
    # Clean up session if exists
    sessions_to_remove = [session_id for session_id, data in chat_sessions.items() if data.get('sid') == sid]
    for session_id in sessions_to_remove:
        if session_id in chat_sessions:
            del chat_sessions[session_id]
        if session_id in session_last_activity:
            del session_last_activity[session_id]

@sio.event
async def join_session(sid, data):
    """Handle joining a chat session"""
    session_id = data.get('session_id')
    if not session_id:
        await sio.emit('error', {'message': 'Session ID required'}, room=sid)
        return
    
    # Join session room
    await sio.enter_room(sid, session_id)
    
    # Initialize session data if it doesn't exist
    if session_id not in chat_sessions:
        chat_sessions[session_id] = {
            'sid': sid,
            'user_id': connected_users.get(sid, {}).get('user_id'),
            'messages': [],
            'context': {},
            'created_at': datetime.now()
        }
        session_last_activity[session_id] = datetime.now()
    
    logger.info(f"Session {session_id} joined by {sid}")
    await sio.emit('session_joined', {'session_id': session_id}, room=session_id)

@sio.event
async def leave_session(sid, data):
    """Handle leaving a chat session"""
    session_id = data.get('session_id')
    if not session_id:
        return
    
    # Leave session room
    await sio.leave_room(sid, session_id)
    
    # Clean up session data
    if session_id in chat_sessions:
        del chat_sessions[session_id]
    if session_id in session_last_activity:
        del session_last_activity[session_id]
    
    logger.info(f"Session {session_id} left by {sid}")
    await sio.emit('session_left', {'session_id': session_id}, room=session_id)


@sio.event
async def chat_message(sid, data):
    """Handle chat message with database access"""
    session_id = data.get('session_id')
    message = data.get('message')
    weather_data = data.get('weather_data')
    
    if not session_id or not message:
        await sio.emit('error', {'message': 'Session ID and message required'}, room=sid)
        return
    
    if session_id not in chat_sessions:
        await sio.emit('error', {'message': 'Invalid session'}, room=sid)
        return
    
    # Get user ID from session
    user_id = chat_sessions[session_id].get('user_id')
    logger.info(f"Retrieved user_id from session: {user_id} for session: {session_id}")
    
    if not user_id:
        logger.error(f"No user_id found in session: {session_id}")
        await sio.emit('error', {'message': 'User not authenticated properly'}, room=session_id)
        return
    
    # Update last activity
    session_last_activity[session_id] = datetime.now()
    
    # Add user message to session
    chat_sessions[session_id]['messages'].append({
        'role': 'user',
        'content': message,
        'timestamp': datetime.now()
    })
    
    try:
        # Create database session
        db = next(get_db())
        
        # Process message with LLM and closet knowledge
        response_data = await process_chat_message(
            session_id, message, weather_data, sid, db=db, user_id=user_id
        )
        
        # Send response
        await sio.emit('chat_response', response_data, room=session_id)
        
        # Add assistant message to session
        chat_sessions[session_id]['messages'].append({
            'role': 'assistant',
            'content': response_data['message'],
            'outfit_items': response_data.get('outfit_items', []),
            'timestamp': datetime.now()
        })
        
        # Close database session
        db.close()
        
    except Exception as e:
        logger.error(f"Error processing message: {e}")
        await sio.emit('error', {'message': 'Failed to process message'}, room=session_id)


def filter_items_by_garment_group(search_results: list) -> list:
    """Filter search results to select exactly one item per garment_group"""
    try:
        # Group items by garment_group
        garment_groups = {}
        
        for item in search_results:
            garment_group = item.get('garment_group', 'unknown')
            
            # If we haven't seen this garment group yet, add this item
            if garment_group not in garment_groups:
                garment_groups[garment_group] = item
            else:
                # Keep the item with higher similarity score if available
                existing_score = garment_groups[garment_group].get('similarity', 0)
                current_score = item.get('similarity', 0)
                if current_score > existing_score:
                    garment_groups[garment_group] = item
        
        # Convert back to list, prioritizing common outfit groups
        priority_order = ['Top', 'Bottom', 'Outerwear', 'One Piece', 'Dress', 'Shoes', 'Accessories']
        filtered_items = []
        
        # Add items in priority order
        for group in priority_order:
            if group in garment_groups:
                filtered_items.append(garment_groups[group])
        
        # Add any remaining groups
        for group, item in garment_groups.items():
            if group not in priority_order:
                filtered_items.append(item)
        
        logger.info(f"Filtered {len(search_results)} items to {len(filtered_items)} items by garment group")
        return filtered_items
        
    except Exception as e:
        logger.error(f"Error filtering items by garment group: {str(e)}")
        return search_results[:5]  # Fallback to first 5 items


async def get_dynamic_outfits(db: Session, storage_service: StorageService, user_id: int, intent: Dict[str, Any], context: str) -> list:
    """Get dynamic outfit recommendations using vector search and database queries"""
    try:
        from app.crud import item as item_crud
        
        # Extract intent parameters
        vibe_query = intent.get('vibe_query', '')
        target_garments = intent.get('target_garments', {})
        preferred_categories = target_garments.get('categories', ['top', 'bottom'])
        preferred_count = target_garments.get('preferred_count', 2)
        
        # Determine outfit structure based on weather and context
        outfit_structure = determine_outfit_structure(context, vibe_query)
        
        # Build search query for vector search
        search_query = build_search_query(intent, context)
        
        # Search for items using vector search
        search_results = []
        for category in outfit_structure:
            filters = {
                'category': category,
                'owner_id': user_id
            }
            
            # Use vector search to find matching items
            items = item_crud.search_items_vector(
                db=db,
                query=search_query,
                limit=5,
                filters=filters
            )
            
            if items:
                # Format items for frontend
                formatted_items = []
                for item in items:
                    formatted_item = format_database_item(item)
                    if formatted_item:
                        formatted_items.append(formatted_item)
                
                if formatted_items:
                    search_results.append({
                        'category': category,
                        'items': formatted_items
                    })
        
        # Build outfit combinations
        outfits = build_outfit_combinations(search_results, outfit_structure, preferred_count)
        
        return outfits
            
    except Exception as e:
        logger.error(f"Error getting dynamic outfits: {str(e)}")
        return []


def determine_outfit_structure(context: str, vibe_query: str) -> list:
    """Determine outfit structure based on weather and vibe"""
    context_lower = context.lower()
    vibe_lower = vibe_query.lower()
    
    # Check for weather conditions
    if any(keyword in context_lower for keyword in ['cold', 'cool', 'winter', 'freezing', 'chilly']):
        return ['top', 'bottom', 'outerwear']  # 3-piece for cold
    elif any(keyword in context_lower for keyword in ['hot', 'warm', 'summer', 'sunny']):
        return ['dress']  # 1-piece for hot
    elif any(keyword in vibe_lower for keyword in ['formal', 'office', 'business', 'work']):
        return ['top', 'bottom']  # 2-piece for formal
    else:
        return ['top', 'bottom']  # Default 2-piece


def build_search_query(intent: Dict[str, Any], context: str) -> str:
    """Build search query for vector search"""
    query_parts = []
    
    # Add vibe/mode information
    vibe = intent.get('vibe_query', '')
    mode = intent.get('mode', '')
    if vibe:
        query_parts.append(vibe)
    if mode:
        query_parts.append(mode)
    
    # Add context information
    if context:
        query_parts.append(context)
    
    # Add preferred colors/styles
    preferences = intent.get('preferences', {})
    colors = preferences.get('colors', [])
    styles = preferences.get('styles', [])
    
    query_parts.extend(colors)
    query_parts.extend(styles)
    
    return ' '.join(query_parts)


def format_database_item(item) -> Dict[str, Any]:
    """Format database item for frontend response"""
    try:
        # Parse image URLs from JSON string if needed
        image_urls = []
        if hasattr(item, 'image_urls') and item.image_urls:
            if isinstance(item.image_urls, str):
                try:
                    import json
                    image_urls = json.loads(item.image_urls)
                except json.JSONDecodeError:
                    image_urls = [item.image_urls]
            else:
                image_urls = item.image_urls
        
        return {
            "id": item.id,
            "name": item.title,
            "category": item.category,
            "color": getattr(item, 'color', 'unknown'),
            "image_url": image_urls[0] if image_urls else "/uploads/default.jpg",
            "formality": getattr(item, 'formality', 'casual'),
            "material": getattr(item, 'material', 'unknown'),
            "pattern": getattr(item, 'pattern', 'unknown')
        }
    except Exception as e:
        logger.error(f"Error formatting database item: {str(e)}")
        return None


def build_outfit_combinations(search_results: list, outfit_structure: list, preferred_count: int) -> list:
    """Build outfit combinations from search results"""
    try:
        outfits = []
        
        # Create a mapping of category to items
        category_items = {}
        for result in search_results:
            category = result['category']
            items = result['items']
            category_items[category] = items
        
        # Build one outfit combination
        outfit_items = []
        
        for category in outfit_structure:
            if category in category_items and category_items[category]:
                # Take the first item from each category
                outfit_items.append(category_items[category][0])
        
        # Only return outfit if we have items
        if outfit_items:
            outfits.append({
                "items": outfit_items
            })
        
        return outfits
        
    except Exception as e:
        logger.error(f"Error building outfit combinations: {str(e)}")
        return []


async def get_comprehensive_database_context(db: Session, user_id: int) -> Dict[str, Any]:
    """Gather all database tables and vector data for LLM context"""
    try:
        from app.models.item import Item
        from app.models.laundry import Laundry, LaundryStatus
        from app.models.item_image import ItemImage
        from app.models.prediction import Prediction
        from sqlalchemy.orm import joinedload
        from app.core.vector_db import vector_db
        
        # Get all user's items with full relationships
        items = db.query(Item).options(
            joinedload(Item.images),
            joinedload(Item.prediction),
            joinedload(Item.laundry_entries),
            joinedload(Item.laundry_status)
        ).filter(Item.owner_id == user_id).all()
        
        # Get all laundry entries
        laundry_entries = db.query(Laundry).filter(Laundry.user_id == user_id).all()
        
        # Get all laundry status entries
        laundry_status = db.query(LaundryStatus).join(Item).filter(Item.owner_id == user_id).all()
        
        # Get all item images
        item_images = db.query(ItemImage).join(Item).filter(Item.owner_id == user_id).all()
        
        # Get all predictions
        predictions = db.query(Prediction).join(Item).filter(Item.owner_id == user_id).all()
        
        # Get vector data for user's items
        vector_data = {}
        if vector_db.collection:
            try:
                # Get vector data for all user items
                user_item_ids = [str(item.id) for item in items]
                if user_item_ids:
                    vector_results = vector_db.collection.get(ids=user_item_ids)
                    
                    # Organize vector data by item ID
                    for i, item_id in enumerate(vector_results.get('ids', [])):
                        if i < len(vector_results.get('metadatas', [])):
                            vector_data[item_id] = {
                                'metadata': vector_results['metadatas'][i],
                                'embedding_available': True
                            }
            except Exception as e:
                logger.warning(f"Failed to retrieve vector data: {e}")
        
        # Format data for LLM consumption
        context = {
            'user_items': [],
            'laundry_data': [],
            'item_images': [],
            'predictions': [],
            'vector_embeddings': vector_data,
            'summary_stats': {
                'total_items': len(items),
                'items_in_laundry': len([le for le in laundry_entries if le.in_laundry]),
                'items_available': len([le for le in laundry_entries if not le.in_laundry]),
                'total_images': len(item_images),
                'total_predictions': len(predictions)
            }
        }
        
        # Format items with all details
        for item in items:
            item_data = {
                'id': item.id,
                'title': item.title,
                'category': item.category,
                'garment_group': item.garment_group,
                'color': item.color,
                'pattern': item.pattern,
                'material': item.material,
                'formality': item.formality,
                'is_owned': item.is_owned,
                'created_at': item.created_at.isoformat() if item.created_at else None,
                'updated_at': item.updated_at.isoformat() if item.updated_at else None,
                'images': [{'id': img.id, 'url': img.url} for img in item.images],
                'prediction': {
                    'category': item.prediction.predicted_category if item.prediction else None,
                    'category_confidence': item.prediction.category_confidence if item.prediction else None,
                    'garment_group': item.prediction.predicted_garment_group if item.prediction else None,
                    'garment_group_confidence': item.prediction.garment_group_confidence if item.prediction else None,
                    'color': item.prediction.predicted_color if item.prediction else None,
                    'color_confidence': item.prediction.color_confidence if item.prediction else None,
                    'pattern': item.prediction.predicted_pattern if item.prediction else None,
                    'pattern_confidence': item.prediction.pattern_confidence if item.prediction else None,
                    'material': item.prediction.predicted_material if item.prediction else None,
                    'material_confidence': item.prediction.material_confidence if item.prediction else None,
                    'formality': item.prediction.predicted_formality if item.prediction else None,
                    'formality_confidence': item.prediction.formality_confidence if item.prediction else None,
                } if item.prediction else None,
                'laundry_status': {
                    'in_laundry': item.laundry_status[0].in_laundry if item.laundry_status and len(item.laundry_status) > 0 else False,
                    'wear_count': item.laundry_status[0].wear_count if item.laundry_status and len(item.laundry_status) > 0 else 0,
                    'wear_date': item.laundry_status[0].wear_date.isoformat() if item.laundry_status and len(item.laundry_status) > 0 and item.laundry_status[0].wear_date else None,
                    'wash_date': item.laundry_status[0].wash_date.isoformat() if item.laundry_status and len(item.laundry_status) > 0 and item.laundry_status[0].wash_date else None,
                } if item.laundry_status and len(item.laundry_status) > 0 else {
                    'in_laundry': False,
                    'wear_count': 0,
                    'wear_date': None,
                    'wash_date': None,
                }
            }
            context['user_items'].append(item_data)
        
        # Format laundry data
        for entry in laundry_entries:
            context['laundry_data'].append({
                'id': entry.id,
                'item_id': entry.item_id,
                'wear_date': entry.wear_date.isoformat() if entry.wear_date else None,
                'wash_date': entry.wash_date.isoformat() if entry.wash_date else None,
                'wear_count': entry.wear_count,
                'in_laundry': entry.in_laundry,
                'created_at': entry.created_at.isoformat() if entry.created_at else None,
                'updated_at': entry.updated_at.isoformat() if entry.updated_at else None,
            })
        
        # Format item images
        for img in item_images:
            context['item_images'].append({
                'id': img.id,
                'item_id': img.item_id,
                'url': img.url,
                'created_at': img.created_at.isoformat() if img.created_at else None,
            })
        
        # Format predictions
        for pred in predictions:
            context['predictions'].append({
                'id': pred.id,
                'item_id': pred.item_id,
                'predicted_category': pred.predicted_category,
                'category_confidence': pred.category_confidence,
                'predicted_garment_group': pred.predicted_garment_group,
                'garment_group_confidence': pred.garment_group_confidence,
                'predicted_pattern': pred.predicted_pattern,
                'pattern_confidence': pred.pattern_confidence,
                'predicted_color': pred.predicted_color,
                'color_confidence': pred.color_confidence,
                'predicted_formality': pred.predicted_formality,
                'formality_confidence': pred.formality_confidence,
                'predicted_material': pred.predicted_material,
                'material_confidence': pred.material_confidence,
                'created_at': pred.created_at.isoformat() if pred.created_at else None,
            })
        
        return context
        
    except Exception as e:
        logger.error(f"Error gathering comprehensive database context: {e}")
        return {
            'user_items': [],
            'laundry_data': [],
            'item_images': [],
            'predictions': [],
            'vector_embeddings': {},
            'summary_stats': {'error': str(e)}
        }


async def get_semantic_search_context(db: Session, user_id: int, message: str) -> Dict[str, Any]:
    """Get relevant items using semantic search based on user query"""
    try:
        # Extract key terms from message for semantic search
        search_terms = extract_search_terms(message) or []
        
        relevant_items = []
        
        # Perform semantic search for each term
        for term in search_terms[:3]:  # Limit to prevent too many searches
            try:
                # Search using vector database
                from app.core.vector_db import vector_db
                from app.services.clip_service import ClipService
                clip_service = ClipService()
                
                vector_results = vector_db.search_items_by_text_query(
                    text_query=term,
                    clip_service=clip_service,
                    n_results=5,
                    user_id=user_id,
                    exclude_laundry=True
                )
                
                # Convert vector results to item details
                if vector_results and vector_results.get('ids'):
                    from app.models.item import Item
                    item_ids = [int(id) for id in vector_results['ids'] if id.isdigit()]
                    items = db.query(Item).filter(
                        Item.id.in_(item_ids),
                        Item.owner_id == user_id
                    ).all()
                    
                    for item in items:
                        item_data = {
                            'id': item.id,
                            'title': item.title or 'Unknown',
                            'category': item.category or 'Unknown',
                            'garment_group': item.garment_group or 'Unknown',
                            'color': item.color or 'Unknown',
                            'pattern': item.pattern or 'Unknown',
                            'material': item.material or 'Unknown',
                            'formality': item.formality or 'casual',
                            'similarity_score': 0.8,  # Mock score for now
                            'relevance_reason': f'Matched search term: "{term}"'
                        }
                        relevant_items.append(item_data)
                        
            except Exception as e:
                logger.warning(f"Semantic search failed for term '{term}': {e}")
                continue
        
        # Remove duplicates and sort by relevance
        seen_ids = set()
        unique_items = []
        for item in relevant_items:
            if item and 'id' in item and item['id'] not in seen_ids:
                seen_ids.add(item['id'])
                unique_items.append(item)
        
        return {
            'semantic_matches': unique_items[:10],  # Limit to top 10
            'search_terms_used': search_terms or [],
            'total_matches': len(unique_items)
        }
        
    except Exception as e:
        logger.error(f"Error in semantic search context: {e}")
        return {
            'semantic_matches': [],
            'search_terms_used': [],
            'total_matches': 0
        }


def extract_search_terms(message: str) -> list:
    """Extract relevant search terms from user message"""
    # Common fashion/clothing keywords to look for
    fashion_keywords = [
        'shirt', 't-shirt', 'blouse', 'top', 'sweater', 'hoodie', 'jacket', 'coat',
        'pants', 'jeans', 'trousers', 'skirt', 'dress', 'shorts',
        'blue', 'black', 'white', 'red', 'green', 'yellow', 'pink', 'purple', 'gray', 'brown',
        'casual', 'formal', 'sporty', 'elegant', 'comfortable', 'professional',
        'cotton', 'denim', 'silk', 'wool', 'linen', 'polyester',
        'striped', 'checked', 'solid', 'floral', 'polka dot', 'geometric',
        'summer', 'winter', 'spring', 'fall', 'warm', 'cold', 'light', 'heavy'
    ]
    
    message_lower = message.lower()
    found_terms = []
    
    # Extract fashion-related terms
    for keyword in fashion_keywords:
        if keyword in message_lower:
            found_terms.append(keyword)
    
    # Also extract color combinations
    import re
    color_patterns = [
        r'\b(light|dark)\s+(blue|black|white|red|green|yellow|pink|purple|gray|brown)\b',
        r'\b(blue|black|white|red|green|yellow|pink|purple|gray|brown)\s+(shirt|pants|dress|skirt|jacket)\b'
    ]
    
    for pattern in color_patterns:
        matches = re.findall(pattern, message_lower)
        for match in matches:
            if isinstance(match, tuple):
                found_terms.append(' '.join(match))
            else:
                found_terms.append(match)
    
    # Remove duplicates and return
    return list(set(found_terms))


async def process_chat_message(session_id: str, message: str, weather_data, sid: str, db: Session = None, user_id: int = None) -> Dict[str, Any]:
    """Process chat message using LLM with complete database knowledge"""
    try:
        logger.info(f"Processing chat message - Session: {session_id}, User ID: {user_id}, Message: {message[:50]}...")
        
        # Build context from session history
        session_context = chat_sessions.get(session_id, {'messages': []})
        messages = session_context.get('messages', [])[-10:]  # Last 10 messages for context
        
        # Get comprehensive database context
        db_context = await get_comprehensive_database_context(db, user_id) if db and user_id else {}
        
        # Get semantic search context for relevant items
        semantic_context = await get_semantic_search_context(db, user_id, message) if db and user_id else {}
        
        # Ensure we have valid context dictionaries
        db_context = db_context or {}
        semantic_context = semantic_context or {}
        
        # Safely get summary stats
        summary_stats = db_context.get('summary_stats', {})
        if summary_stats is None:
            summary_stats = {}
        
        logger.info(f"Database context gathered - Total items: {summary_stats.get('total_items', 0)}")
        logger.info(f"Semantic search found {semantic_context.get('total_matches', 0)} relevant items")
        
        # Create enhanced database summary for LLM with semantic results
        database_summary = f"""
ENHANCED DATABASE CONTEXT WITH SEMANTIC SEARCH:

SUMMARY STATISTICS:
- Total Items: {summary_stats.get('total_items', 0)}
- Items Available: {summary_stats.get('items_available', 0)}
- Items in Laundry: {summary_stats.get('items_in_laundry', 0)}
- Total Images: {summary_stats.get('total_images', 0)}
- Total Predictions: {summary_stats.get('total_predictions', 0)}

SEMANTIC SEARCH RESULTS:
- Search Terms Used: {', '.join(semantic_context.get('search_terms_used', []))}
- Relevant Items Found: {semantic_context.get('total_matches', 0)}

RELEVANT ITEMS FROM YOUR WARDROBE:
"""
        
        # Add semantic search results first (most relevant)
        semantic_matches = semantic_context.get('semantic_matches', [])
        if semantic_matches:
            for item in semantic_matches[:5]:  # Top 5 semantic matches
                if item:  # Ensure item is not None
                    database_summary += f"""
🎯 SEMANTIC MATCH - Item ID: {item.get('id', 'Unknown')}
- Title: {item.get('title', 'Unknown')}
- Category: {item.get('category', 'Unknown')}
- Garment Group: {item.get('garment_group', 'Unknown')}
- Color: {item.get('color', 'Unknown')}
- Pattern: {item.get('pattern', 'Unknown')}
- Material: {item.get('material', 'Unknown')}
- Formality: {item.get('formality', 'Unknown')}
- Relevance: {item.get('relevance_reason', 'Unknown')}
"""
        
        # Add general item information
        user_items = db_context.get('user_items', [])
        if user_items:
            database_summary += "\n\nALL YOUR ITEMS (sample):\n"
            for item in user_items[:10]:  # Limit to prevent overflow
                if item:  # Ensure item is not None
                    # Extract prediction data safely
                    prediction = item.get('prediction', {})
                    pred_category = prediction.get('category') if prediction else 'None'
                    pred_confidence = prediction.get('category_confidence', 0) if prediction else 0
                    
                    database_summary += f"""
Item ID: {item.get('id', 'Unknown')}
- Title: {item.get('title', 'Unknown')}
- Category: {item.get('category', 'Unknown')}
- Garment Group: {item.get('garment_group', 'Unknown')}
- Color: {item.get('color', 'Unknown')}
- Pattern: {item.get('pattern', 'Unknown')}
- Material: {item.get('material', 'Unknown')}
- Formality: {item.get('formality', 'Unknown')}
- Is Owned: {item.get('is_owned', False)}
- Images: {len(item.get('images', []))} images available
- Laundry Status: In Laundry: {item.get('laundry_status', {}).get('in_laundry', False) if item.get('laundry_status') else False}, Wear Count: {item.get('laundry_status', {}).get('wear_count', 0) if item.get('laundry_status') else 0}
- AI Predictions: Category: {pred_category} (confidence: {pred_confidence:.2f})
- Vector Embedding: {'Available' if str(item.get('id', '')) in db_context.get('vector_embeddings', {}) else 'Not Available'}
"""
        
        # Add laundry tracking information
        laundry_data = db_context.get('laundry_data', [])
        if laundry_data:
            database_summary += "\n\nLAUNDRY TRACKING:\n"
            for entry in laundry_data[:5]:
                if entry:  # Ensure entry is not None
                    database_summary += f"- Item {entry.get('item_id', 'Unknown')}: Worn {entry.get('wear_count', 0)} times, Currently in laundry: {entry.get('in_laundry', False)}\n"
        
        # Add vector database summary
        vector_count = len(db_context.get('vector_embeddings', {}))
        database_summary += f"\nVECTOR DATABASE: {vector_count} items have CLIP embeddings for similarity search\n"
        
        # Weather context
        weather_context = ""
        if weather_data:
            weather_context = f"Current weather: {weather_data.get('condition', 'unknown')}, {weather_data.get('temperature', 'unknown')}°C, Humidity: {weather_data.get('humidity', 'unknown')}%"
        
        # Create enhanced RAG system prompt
        system_prompt = f"""You are an advanced AI fashion stylist with complete access to the user's entire wardrobe database, including all tables, relationships, vector embeddings, and semantic search capabilities.

{database_summary}

{weather_context}

ENHANCED RAG CAPABILITIES:
- You have access to ALL user items, images, laundry status, AI predictions, and vector embeddings
- SEMANTIC SEARCH: I've already found items most relevant to your query using advanced similarity search
- You can perform additional semantic similarity searches using CLIP embeddings
- You track laundry cycles and wear counts
- You have AI-generated predictions for item attributes with confidence scores
- You understand item relationships and metadata

RAG GUIDELINES:
- Use the SEMANTIC SEARCH RESULTS first - these are items most relevant to the user's query
- Consider laundry status when recommending items (avoid items in laundry)
- Leverage AI predictions for better understanding of item attributes
- Use vector embeddings for semantic similarity when appropriate
- Consider wear patterns and laundry cycles
- Provide detailed, knowledgeable responses using all available data
- If asked about specific items, describe them by their attributes without including IDs
- For outfit recommendations, consider color coordination, style compatibility, and occasion appropriateness
- Always base your answers on the actual database content provided above

RESPONSE STYLE:
- Professional, knowledgeable, and highly personalized
- Do NOT include item IDs in your text response - focus on descriptions and recommendations
- Provide comprehensive fashion advice using all available data
- Be conversational but authoritative as a fashion expert
- When mentioning items, describe them by their attributes (color, style, etc.) without including IDs
- Item IDs will be automatically included in the structured outfit recommendations data"""

        # Format messages for Ollama
        ollama_messages = [
            {'role': 'system', 'content': system_prompt}
        ]
        
        # Add conversation history
        for msg in messages:
            if msg:  # Ensure msg is not None
                ollama_messages.append({
                    'role': msg.get('role', 'user'),
                    'content': msg.get('content', '')
                })
        
        # Add current message
        ollama_messages.append({
            'role': 'user',
            'content': message
        })
        
        # Get LLM response
        ollama_service = OllamaService()
        try:
            llm_response = await ollama_service.chat_completion(
                messages=ollama_messages,
                model='llama3.2',
                temperature=0.7
            )
            response_text = llm_response.get('message', {}).get('content', 'I need to think about that...')
        except Exception as e:
            logger.error(f"Ollama error: {str(e)}")
            # Check if it's a model availability issue
            if "not found" in str(e).lower() or "model" in str(e).lower():
                response_text = "I apologize, but the AI model is not available. Please ensure Ollama is running with the llama3.2 model installed. You can install it by running: ollama pull llama3.2"
            else:
                response_text = "I apologize, but I'm having trouble connecting to the AI service. Please try again in a moment."
        
        # Generate outfit recommendations if requested using enhanced data
        outfit_items = []
        include_item_display = False
        
        # Check if user is asking about their items in general
        item_request_keywords = ['what items', 'what do i have', 'show me my', 'my wardrobe', 'my clothes', 'my items', 'what clothes', 'what garments']
        is_item_request = any(word in message.lower() for word in item_request_keywords)
        
        # Check if user wants outfit recommendations
        is_outfit_request = any(word in message.lower() for word in ['outfit', 'wear', 'recommend', 'suggest', 'what should', 'dress me'])
        
        if is_item_request and db and user_id:
            # Generate item display data for general item requests
            outfit_items = await get_item_display_data(db_context)
            include_item_display = True
        elif is_outfit_request and db and user_id:
            # Generate outfit recommendations for outfit requests
            outfit_items = await get_enhanced_outfit_recommendations(message, weather_data, db_context)
        
        return {
            'session_id': session_id,
            'message': response_text,
            'outfit_items': outfit_items,
            'database_context_used': {
                'total_items': summary_stats.get('total_items', 0),
                'vector_embeddings_available': len(db_context.get('vector_embeddings', {})),
                'items_in_laundry': summary_stats.get('items_in_laundry', 0),
                'semantic_matches_found': semantic_context.get('total_matches', 0),
                'search_terms_used': semantic_context.get('search_terms_used', [])
            }
        }
        
    except Exception as e:
        logger.error(f"Error in process_chat_message: {e}")
        return {
            'session_id': session_id,
            'message': 'I apologize, but I encountered an error while processing your request. Please try again.',
            'outfit_items': []
        }


async def get_item_display_data(db_context: Dict[str, Any]) -> list:
    """Get user items formatted for display in chat"""
    try:
        logger.info(f"Getting item display data - db_context keys: {list(db_context.keys())}")
        
        user_items = db_context.get('user_items', [])
        
        logger.info(f"User items for display: {len(user_items)}")
        
        if not user_items:
            logger.warning("No user items found for display")
            return []
        
        # Filter available items (not in laundry)
        available_items = [item for item in user_items if not item.get('laundry_status', {}).get('in_laundry', False)]
        
        logger.info(f"Available items for display: {len(available_items)}")
        
        # Format items as individual "outfits" for display
        display_items = []
        
        for item in available_items[:10]:  # Limit to 10 items for display
            # Get image URL
            image_url = None
            if item.get('images'):
                image_url = item['images'][0]['url']
            
            garment_group = item.get('garment_group', '').lower()
            
            # Only create display item if it has valid garment group data
            if garment_group in ['top', 'bottom', 'dress']:
                display_item = {
                    'recommendation_reason': f"Your {item.get('color', '')} {item.get('title', '')} - {item.get('category', '')}"
                }
                
                if garment_group == 'top':
                    display_item.update({
                        'top_item_id': item['id'],
                        'top_name': item['title'],
                        'top_image_url': image_url,
                        'bottom_item_id': None,
                        'bottom_name': None,
                        'bottom_image_url': None,
                        'dress_item_id': None,
                        'dress_name': None,
                        'dress_image_url': None,
                    })
                elif garment_group == 'bottom':
                    display_item.update({
                        'top_item_id': None,
                        'top_name': None,
                        'top_image_url': None,
                        'bottom_item_id': item['id'],
                        'bottom_name': item['title'],
                        'bottom_image_url': image_url,
                        'dress_item_id': None,
                        'dress_name': None,
                        'dress_image_url': None,
                    })
                elif garment_group == 'dress':
                    display_item.update({
                        'top_item_id': None,
                        'top_name': None,
                        'top_image_url': None,
                        'bottom_item_id': None,
                        'bottom_name': None,
                        'bottom_image_url': None,
                        'dress_item_id': item['id'],
                        'dress_name': item['title'],
                        'dress_image_url': image_url,
                    })
                
                display_items.append(display_item)
        
        logger.info(f"Formatted {len(display_items)} items for display")
        return display_items
        
    except Exception as e:
        logger.error(f"Error in get_item_display_data: {e}")
        return []


async def get_enhanced_outfit_recommendations(message: str, weather_data, db_context: Dict[str, Any]) -> list:
    """Get enhanced outfit recommendations using comprehensive database context"""
    try:
        logger.info(f"Getting outfit recommendations - db_context keys: {list(db_context.keys())}")
        
        user_items = db_context.get('user_items', [])
        vector_embeddings = db_context.get('vector_embeddings', {})
        
        logger.info(f"User items count: {len(user_items)}")
        logger.info(f"Vector embeddings count: {len(vector_embeddings)}")
        
        if not user_items:
            logger.warning("No user items found in db_context")
            return []
        
        # Filter available items (not in laundry)
        available_items = [item for item in user_items if not item.get('laundry_status', {}).get('in_laundry', False)]
        
        logger.info(f"Available items (not in laundry): {len(available_items)}")
        
        if not available_items:
            logger.warning("No available items (all in laundry)")
            return []
        
        # Categorize items
        tops = [item for item in available_items if item.get('garment_group') == 'Top']
        bottoms = [item for item in available_items if item.get('garment_group') == 'Bottom']
        dresses = [item for item in available_items if item.get('garment_group') == 'Dress']
        
        logger.info(f"Categorized - Tops: {len(tops)}, Bottoms: {len(bottoms)}, Dresses: {len(dresses)}")
        
        outfits = []
        
        # Enhanced recommendation logic using AI predictions and vector data
        wants_dress = any(word in message.lower() for word in ['dress', 'one piece', 'single piece'])
        
        if wants_dress and dresses:
            # Score dresses based on AI predictions and weather
            scored_dresses = []
            for dress in dresses:
                score = 0
                
                # Use AI predictions for scoring
                prediction = dress.get('prediction', {})
                if prediction:
                    # Boost confidence in predictions
                    if prediction.get('category_confidence', 0) > 0.8:
                        score += 2
                    if prediction.get('garment_group_confidence', 0) > 0.8:
                        score += 2
                
                # Weather-based scoring
                if weather_data:
                    temp = weather_data.get('temperature', 20)
                    if temp < 10 and 'warm' in dress.get('material', '').lower():
                        score += 3
                    elif temp > 25 and 'light' in dress.get('material', '').lower():
                        score += 3
                
                # Vector embedding availability bonus
                if str(dress['id']) in vector_embeddings:
                    score += 1
                
                scored_dresses.append({**dress, '_score': score})
            
            # Sort by score and select best
            scored_dresses.sort(key=lambda x: x.get('_score', 0), reverse=True)
            best_dress = scored_dresses[0]
            
            outfits.append({
                'dress_item_id': best_dress['id'],
                'dress_name': best_dress['title'],
                'dress_image_url': best_dress['images'][0]['url'] if best_dress.get('images') else None,
                'top_item_id': None,
                'bottom_item_id': None,
                'top_name': None,
                'bottom_name': None,
                'recommendation_reason': f"Perfect {best_dress.get('color', '')} {best_dress.get('title', '')} selected based on AI predictions and weather compatibility"
            })
            
        elif tops and bottoms:
            # Enhanced top + bottom matching
            scored_combinations = []
            
            for top in tops[:10]:  # Limit combinations for performance
                for bottom in bottoms[:10]:
                    score = 0
                    
                    # Color coordination bonus
                    top_color = top.get('color', '').lower()
                    bottom_color = bottom.get('color', '').lower()
                    
                    # Basic color compatibility
                    if top_color == bottom_color:
                        score += 1
                    elif any(neutral in top_color for neutral in ['black', 'white', 'gray', 'navy']):
                        score += 1
                    elif any(neutral in bottom_color for neutral in ['black', 'white', 'gray', 'navy']):
                        score += 1
                    
                    # Style compatibility
                    top_formality = top.get('formality', '').lower()
                    bottom_formality = bottom.get('formality', '').lower()
                    if top_formality == bottom_formality:
                        score += 2
                    
                    # AI prediction confidence
                    top_pred = top.get('prediction', {})
                    bottom_pred = bottom.get('prediction', {})
                    if top_pred.get('category_confidence', 0) > 0.8:
                        score += 1
                    if bottom_pred.get('category_confidence', 0) > 0.8:
                        score += 1
                    
                    scored_combinations.append({
                        'top': top,
                        'bottom': bottom,
                        '_score': score
                    })
            
            # Sort by score and select best combination
            scored_combinations.sort(key=lambda x: x.get('_score', 0), reverse=True)
            if scored_combinations:
                best_combo = scored_combinations[0]
                top = best_combo['top']
                bottom = best_combo['bottom']
                
                outfits.append({
                    'top_item_id': top['id'],
                    'top_name': top['title'],
                    'top_image_url': top['images'][0]['url'] if top.get('images') else None,
                    'bottom_item_id': bottom['id'],
                    'bottom_name': bottom['title'],
                    'bottom_image_url': bottom['images'][0]['url'] if bottom.get('images') else None,
                    'dress_item_id': None,
                    'dress_name': None,
                    'dress_image_url': None,
                    'recommendation_reason': f"Great color and style coordination between {top.get('color', '')} {top.get('title', '')} and {bottom.get('color', '')} {bottom.get('title', '')}"
                })
        
        logger.info(f"Final outfit count: {len(outfits)}")
        return outfits
        
    except Exception as e:
        logger.error(f"Error in get_enhanced_outfit_recommendations: {e}")
        return []


