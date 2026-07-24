import torch
import clip
from PIL import Image
from typing import Dict, Optional
from ..constants.garment_labels import GARMENT_LABELS

class GarmentCLIPModel:
    def __init__(self, model_name: str = "ViT-B/32", device: Optional[str] = None):
        self.device = device if device else ("cuda" if torch.cuda.is_available() else "cpu")
        self.model, self.preprocess = clip.load(model_name, device=self.device)

    def preprocess_image(self, image: Image.Image) -> torch.Tensor:
        return self.preprocess(image).unsqueeze(0).to(self.device)

    def _predict(self, image_tensor, labels, prompts):
        text_tokens = clip.tokenize(prompts).to(self.device)

        with torch.no_grad():
            logits_per_image, _ = self.model(image_tensor, text_tokens)
            probs = logits_per_image.softmax(dim=-1)

        confidence, idx = torch.max(probs, 1)
        return labels[idx.item()], confidence.item(), probs

    def predict_with_context(self, image: Image.Image, category: str, category_conf: float) -> Dict:
        image_tensor = self.preprocess_image(image)
        results = {}

        group_labels = GARMENT_LABELS["garment_group"]
        group_prompts = [f"A {label.lower()} clothing item" for label in group_labels]

        group, conf, probs = self._predict(image_tensor, group_labels, group_prompts)
        results["garment_group"] = {"prediction": group, "confidence": conf}

        # Use ResNet34 for category prediction
        results["category"] = {"prediction": category, "confidence": category_conf}

        pattern_labels = GARMENT_LABELS["pattern"]

        pattern_prompts = [
            f"A {category.lower()} with {label.lower()} pattern"
            for label in pattern_labels
        ]

        pattern, conf, probs = self._predict(image_tensor, pattern_labels, pattern_prompts)
        results["pattern"] = {"prediction": pattern, "confidence": conf}

        color_labels = GARMENT_LABELS["color"]

        color_prompts = [
            f"A {label.lower()} {pattern.lower()} {category.lower()}"
            for label in color_labels
        ]

        color, conf, probs = self._predict(image_tensor, color_labels, color_prompts)
        results["color"] = {"prediction": color, "confidence": conf}

        formality_labels = GARMENT_LABELS["formality"]

        formality_prompts = [
            f"A {label.lower()} {category.lower()} with {pattern.lower()} design"
            for label in formality_labels
        ]

        formality, conf, probs = self._predict(image_tensor, formality_labels, formality_prompts)
        results["formality"] = {"prediction": formality, "confidence": conf}

        material_labels = GARMENT_LABELS["material"]

        material_prompts = [
            f"A {label.lower()} {category.lower()}"
            for label in material_labels
        ]

        material, conf, probs = self._predict(image_tensor, material_labels, material_prompts)
        results["material"] = {"prediction": material, "confidence": conf}

        return results


if __name__ == "__main__":
    model = GarmentCLIPModel()

    image = Image.open("test.jpeg").convert("RGB")
    predictions = model.predict_with_context(image, "shirt", 0.95)

    print("Garment Attribute Predictions:")
    print("=" * 40)

    for attr, result in predictions.items():
        print(f"\n{attr.replace('_', ' ').title()}:")
        print(f"  Prediction: {result['prediction']}")
        print(f"  Confidence: {result['confidence']:.3f}")