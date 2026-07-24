import sys
import os
from PIL import Image
from rembg import remove
import uuid
import torch

# Add the parent directories to the path when running as script
if __name__ == "__main__":
    current_dir = os.path.dirname(os.path.abspath(__file__))
    app_dir = os.path.dirname(current_dir)
    back_dir = os.path.dirname(app_dir)
    sys.path.append(back_dir)
    # Change working directory to ensure database path resolves correctly
    os.chdir(back_dir)

from app.models.resnet34_model import ResNet34GarmentClassifier
from app.models.Clip_model import GarmentCLIPModel
from app.models.item import Item
from app.models.prediction import Prediction
from app.models.item_image import ItemImage
from app.core.database import SessionLocal

def predictor(file_name: str, img: Image.Image, item_id: int = None):
    img = remove(img)
    classifier = ResNet34GarmentClassifier()
    clip_model = GarmentCLIPModel()
    category, score = classifier.predict_category(image=img)
    clip_result = clip_model.predict_with_context(image=img, category=category, category_conf=score)
    
    db = SessionLocal()
    try:
        prediction = Prediction(
            item_id=item_id,
            predicted_category=clip_result["category"]["prediction"],
            category_confidence=clip_result["category"]["confidence"],
            predicted_garment_group=clip_result["garment_group"]["prediction"],
            garment_group_confidence=clip_result["garment_group"]["confidence"],
            predicted_pattern=clip_result["pattern"]["prediction"],
            pattern_confidence=clip_result["pattern"]["confidence"],
            predicted_color=clip_result["color"]["prediction"],
            color_confidence=clip_result["color"]["confidence"],
            predicted_formality=clip_result["formality"]["prediction"],
            formality_confidence=clip_result["formality"]["confidence"],
            predicted_material=clip_result["material"]["prediction"],
            material_confidence=clip_result["material"]["confidence"]
        )
        db.add(prediction)
        db.commit()
        db.refresh(prediction)
        print(f"Prediction saved with ID: {prediction.id}")
        return clip_result, prediction.id
    except Exception as e:
        db.rollback()
        print(f"Error saving prediction: {e}")
        return clip_result, None
    finally:
        db.close()

def create_item_with_prediction(file_name: str, img: Image.Image, title: str, owner_id: int = None):
    img = remove(img)
    classifier = ResNet34GarmentClassifier()
    clip_model = GarmentCLIPModel()
    category, score = classifier.predict_category(image=img)
    clip_result = clip_model.predict_with_context(image=img, category=category, category_conf=score)
    
    db = SessionLocal()
    try:
        item = Item(
            title=title,
            category=clip_result["category"]["prediction"],
            garment_group=clip_result["garment_group"]["prediction"],
            color=clip_result["color"]["prediction"],
            pattern=clip_result["pattern"]["prediction"],
            material=clip_result["material"]["prediction"],
            formality=clip_result["formality"]["prediction"],
            is_owned=False,
            owner_id=owner_id
        )
        db.add(item)
        db.commit()
        db.refresh(item)
        
        prediction = Prediction(
            item_id=item.id,
            predicted_category=clip_result["category"]["prediction"],
            category_confidence=clip_result["category"]["confidence"],
            predicted_garment_group=clip_result["garment_group"]["prediction"],
            garment_group_confidence=clip_result["garment_group"]["confidence"],
            predicted_pattern=clip_result["pattern"]["prediction"],
            pattern_confidence=clip_result["pattern"]["confidence"],
            predicted_color=clip_result["color"]["prediction"],
            color_confidence=clip_result["color"]["confidence"],
            predicted_formality=clip_result["formality"]["prediction"],
            formality_confidence=clip_result["formality"]["confidence"],
            predicted_material=clip_result["material"]["prediction"],
            material_confidence=clip_result["material"]["confidence"]
        )
        db.add(prediction)
        db.commit()
        db.refresh(prediction)
        
        # Save processed image to garmentImages directory
        current_dir = os.path.dirname(os.path.abspath(__file__))
        app_dir = os.path.dirname(current_dir)
        back_dir = os.path.dirname(app_dir)
        image_filename = f"{uuid.uuid4()}.png"
        image_path = os.path.join(back_dir, "garmentImages", image_filename)
        img.save(image_path)
        
        # Create item image record
        item_image = ItemImage(
            url=f"garmentImages/{image_filename}",
            item_id=item.id
        )
        db.add(item_image)
        db.commit()
        db.refresh(item_image)
        
        # Store vector in ChromaDB
        try:
            import chromadb
            from app.core.config import settings
            
            # Initialize ChromaDB client
            client = chromadb.PersistentClient(path=settings.CHROMA_DB_PATH)
            collection = client.get_or_create_collection(name=settings.CHROMA_COLLECTION_NAME)
            
            # Generate embedding from CLIP model
            image_tensor = clip_model.preprocess_image(img)
            with torch.no_grad():
                image_features = clip_model.model.encode_image(image_tensor)
                embedding = image_features.cpu().numpy().flatten().tolist()
            
            # Store in ChromaDB
            collection.add(
                embeddings=[embedding],
                ids=[f"item_{item.id}"],
                metadatas=[{
                    "item_id": item.id,
                    "title": title,
                    "category": clip_result["category"]["prediction"],
                    "image_url": f"garmentImages/{image_filename}"
                }]
            )
            print(f"Vector stored in ChromaDB for item {item.id}")
            
        except Exception as e:
            print(f"Error storing vector in ChromaDB: {e}")
        
        return item.id
        
    except Exception as e:
        db.rollback()
        print(f"Error creating item and prediction: {e}")
        return None
    finally:
        db.close()

if __name__ == "__main__":
    test_image_path = os.path.join("app", "services", "test.jpeg")
    try:
        test_img = Image.open(test_image_path)
        print(f"Testing predictor with image: {test_image_path}")
        
        item_id = create_item_with_prediction(
            test_image_path, test_img, "Test Shirt", owner_id=1
        )
        
        if item_id:
            print(f"✅ Item created with ID: {item_id}")
        else:
            print("❌ Failed to create item")
            
        print("Test completed successfully!")
    except FileNotFoundError:
        print(f"Test image not found at: {test_image_path}")
        print("Please provide a valid test image path")
    except Exception as e:
        print(f"Error during testing: {e}")
