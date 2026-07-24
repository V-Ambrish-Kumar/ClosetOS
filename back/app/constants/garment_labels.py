# Garment attribute labels and mappings - same as frontend
from typing import Union, List

GARMENT_LABELS = {
    "garment_group": [
        'Top',
        'Bottom', 
        'Dress'
    ],
    
    "category": [
        'Blazer',
        'Blouse',
        'Cardigan',
        'Dress',
        'Hoodie',
        'Jacket',
        'Jeans',
        'Joggers',
        'Jumpsuit',
        'Leggings',
        'Romper',
        'Shirt',
        'Shorts',
        'Skirt',
        'Sweater',
        'Sweatpants',
        'Tank',
        'Tee',
        'Top',
        'Trouser'
    ],
    
    "color": [
        'Black',
        'White',
        'Gray',
        'Brown',
        'Beige',
        'Navy',
        'Blue',
        'Light Blue',
        'Green',
        'Light Green',
        'Red',
        'Pink',
        'Purple',
        'Yellow',
        'Orange',
        'Burgundy',
        'Teal',
        'Olive',
        'Khaki',
        'Cream',
        'Silver',
        'Gold',
        'Multi-color'
    ],
    
    "pattern": [
        'Checked',
        'Colourblocked',
        'Faded',
        'Printed',
        'Solid',
        'Striped',
        'Textured'
    ],
    
    "material": [
        'Cotton',
        'Polyester',
        'Wool',
        'Silk',
        'Linen',
        'Denim',
        'Leather',
        'Nylon',
        'Synthetic'
    ],
    
    "formality": [
        'Casual',
        'Semiformal',
        'Formal',
        'Athletic',
        'Party'
    ]
}

def get_labels(label_type: str) -> List[str]:
    """Get all labels for a given label type"""
    return GARMENT_LABELS.get(label_type, [])

def get_label(label_type: str, index: int) -> str:
    """Get label by index (for backward compatibility)"""
    labels = GARMENT_LABELS.get(label_type, [])
    if 0 <= index < len(labels):
        return labels[index]
    return 'Unknown'

def get_index(label_type: str, label: str) -> int:
    """Get index by label (for backward compatibility)"""
    labels = GARMENT_LABELS.get(label_type, [])
    try:
        return labels.index(label)
    except ValueError:
        return 0

CATEGORY_TO_GARMENT_GROUP = {
    'Blazer': 'Top',
    'Blouse': 'Top',
    'Cardigan': 'Top',
    'Hoodie': 'Top',
    'Jacket': 'Top',
    'Tank': 'Top',
    'Tee': 'Top',
    'Top': 'Top',
    'Shirt': 'Top',
    'Sweater': 'Top',
    
    'Jeans': 'Bottom',
    'Joggers': 'Bottom',
    'Shorts': 'Bottom',
    'Skirt': 'Bottom',
    'Sweatpants': 'Bottom',
    'Trouser': 'Bottom',
    
    'Dress': 'Dress',
    'Jumpsuit': 'Dress',
    'Leggings': 'Dress',
    'Romper': 'Dress'
}

def get_garment_group_from_category(category_label: str) -> str:
    """Get garment group from category label"""
    return CATEGORY_TO_GARMENT_GROUP.get(category_label, 'Top')

def get_garment_group_from_category_index(category_index: int) -> str:
    """Get garment group from category index (for backward compatibility)"""
    category_label = get_label("category", category_index)
    return get_garment_group_from_category(category_label)

def safe_parse_attribute(value: Union[int, str], attribute_type: str) -> str:
    """Parse attribute value and return as label string"""
    if isinstance(value, str):
        return value
    
    if isinstance(value, int):
        return get_label(attribute_type, value)
    
    return get_label(attribute_type, 0)
