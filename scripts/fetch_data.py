"""
Part 0: Reproducible Data Collection Script for Karnataka Crop Disease Knowledge Base.

Downloads publicly accessible agricultural disease & IPM documents from:
- Directorate of Plant Protection, Quarantine & Storage (PPQS / CIBRC), Govt. of India
- ICAR - Indian Institute of Millets Research (ICAR-IIMR)
- ICAR - Central Plantation Crops Research Institute (ICAR-CPCRI)
- Tamil Nadu Agricultural University (TNAU) Agritech Portal

Rules:
- Respects rate limits (1.2s delay between requests)
- Identifies with a standard User-Agent
- Skips already-downloaded files (idempotent / reproducible)
- Extracts clean main text from HTML pages using BeautifulSoup and saves as .txt
- Saves PDFs as-is
- Writes data/docs/sources.json with full citation metadata
- Prints a coverage report (documents per crop) and writes MANUAL_DOWNLOAD.md if any fail
"""

from __future__ import annotations

import json
import re
import time
from datetime import date
from pathlib import Path
from typing import Any

import httpx
from bs4 import BeautifulSoup

ROOT_DIR = Path(__file__).resolve().parent.parent
DOCS_DIR = ROOT_DIR / "data" / "docs"
SOURCES_FILE = DOCS_DIR / "sources.json"
MANUAL_FILE = ROOT_DIR / "MANUAL_DOWNLOAD.md"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (compatible; KarnatakaCropAdvisoryBot/1.0; "
        "Educational VTU Academic Project)"
    )
}
REQUEST_DELAY_SEC = 1.2
MAX_RETRIES = 3

# Verified public sources mapped to canonical Karnataka crop keys
SOURCES_CATALOG: list[dict[str, Any]] = [
    # === PPQS AESA-based IPM Packages (PDFs) ===
    {
        "file": "ppqs_ipm_rice.pdf",
        "title": "AESA Based IPM Package - Rice",
        "publisher": "Directorate of Plant Protection, Quarantine & Storage (PPQS), Govt. of India",
        "publish_date": "2014",
        "url": "https://ppqs.gov.in/sites/default/files/rice.pdf",
        "crops": ["rice"],
        "language": "en",
        "type": "pdf",
    },
    {
        "file": "ppqs_ipm_sorghum.pdf",
        "title": "AESA Based IPM Package - Sorghum (Jowar)",
        "publisher": "Directorate of Plant Protection, Quarantine & Storage (PPQS), Govt. of India",
        "publish_date": "2014",
        "url": "https://ppqs.gov.in/sites/default/files/sorghum_0.pdf",
        "crops": ["jowar"],
        "language": "en",
        "type": "pdf",
    },
    {
        "file": "ppqs_ipm_maize.pdf",
        "title": "AESA Based IPM Package - Maize",
        "publisher": "Directorate of Plant Protection, Quarantine & Storage (PPQS), Govt. of India",
        "publish_date": "2014",
        "url": "https://ppqs.gov.in/sites/default/files/maize.pdf",
        "crops": ["maize"],
        "language": "en",
        "type": "pdf",
    },
    {
        "file": "ppqs_ipm_redgram.pdf",
        "title": "AESA Based IPM Package - Red Gram (Tur / Pigeonpea)",
        "publisher": "Directorate of Plant Protection, Quarantine & Storage (PPQS), Govt. of India",
        "publish_date": "2014",
        "url": "https://ppqs.gov.in/sites/default/files/red_gram.pdf",
        "crops": ["tur"],
        "language": "en",
        "type": "pdf",
    },
    {
        "file": "ppqs_ipm_groundnut.pdf",
        "title": "AESA Based IPM Package - Groundnut",
        "publisher": "Directorate of Plant Protection, Quarantine & Storage (PPQS), Govt. of India",
        "publish_date": "2014",
        "url": "https://ppqs.gov.in/sites/default/files/groundnut.pdf",
        "crops": ["groundnut"],
        "language": "en",
        "type": "pdf",
    },
    {
        "file": "ppqs_ipm_sugarcane.pdf",
        "title": "AESA Based IPM Package - Sugarcane",
        "publisher": "Directorate of Plant Protection, Quarantine & Storage (PPQS), Govt. of India",
        "publish_date": "2014",
        "url": "https://ppqs.gov.in/sites/default/files/sugarcane.pdf",
        "crops": ["sugarcane"],
        "language": "en",
        "type": "pdf",
    },
    {
        "file": "ppqs_ipm_cotton.pdf",
        "title": "AESA Based IPM Package - Cotton",
        "publisher": "Directorate of Plant Protection, Quarantine & Storage (PPQS), Govt. of India",
        "publish_date": "2014",
        "url": "https://ppqs.gov.in/sites/default/files/cotton.pdf",
        "crops": ["cotton"],
        "language": "en",
        "type": "pdf",
    },
    {
        "file": "ppqs_ipm_tomato.pdf",
        "title": "AESA Based IPM Package - Tomato",
        "publisher": "Directorate of Plant Protection, Quarantine & Storage (PPQS), Govt. of India",
        "publish_date": "2014",
        "url": "https://ppqs.gov.in/sites/default/files/tomato.pdf",
        "crops": ["tomato"],
        "language": "en",
        "type": "pdf",
    },
    {
        "file": "ppqs_ipm_chilli.pdf",
        "title": "AESA Based IPM Package - Chillies and Capsicum",
        "publisher": "Directorate of Plant Protection, Quarantine & Storage (PPQS), Govt. of India",
        "publish_date": "2014",
        "url": "https://ppqs.gov.in/sites/default/files/chillies_capsicum.pdf",
        "crops": ["chilli"],
        "language": "en",
        "type": "pdf",
    },
    {
        "file": "ppqs_ipm_arecanut.pdf",
        "title": "AESA Based IPM Package - Arecanut",
        "publisher": "Directorate of Plant Protection, Quarantine & Storage (PPQS), Govt. of India",
        "publish_date": "2014",
        "url": "https://ppqs.gov.in/sites/default/files/arecanut.pdf",
        "crops": ["arecanut"],
        "language": "en",
        "type": "pdf",
    },
    {
        "file": "ppqs_ipm_coconut.pdf",
        "title": "AESA Based IPM Package - Coconut",
        "publisher": "Directorate of Plant Protection, Quarantine & Storage (PPQS), Govt. of India",
        "publish_date": "2014",
        "url": "https://ppqs.gov.in/sites/default/files/coconut.pdf",
        "crops": ["coconut"],
        "language": "en",
        "type": "pdf",
    },
    {
        "file": "ppqs_ipm_banana.pdf",
        "title": "AESA Based IPM Package - Banana",
        "publisher": "Directorate of Plant Protection, Quarantine & Storage (PPQS), Govt. of India",
        "publish_date": "2014",
        "url": "https://ppqs.gov.in/sites/default/files/banana.pdf",
        "crops": ["banana"],
        "language": "en",
        "type": "pdf",
    },
    {
        "file": "ppqs_ipm_grapes.pdf",
        "title": "AESA Based IPM Package - Grapes",
        "publisher": "Directorate of Plant Protection, Quarantine & Storage (PPQS), Govt. of India",
        "publish_date": "2014",
        "url": "https://ppqs.gov.in/sites/default/files/grape.pdf",
        "crops": ["grapes"],
        "language": "en",
        "type": "pdf",
    },
    {
        "file": "ppqs_ipm_pomegranate.pdf",
        "title": "AESA Based IPM Package - Pomegranate",
        "publisher": "Directorate of Plant Protection, Quarantine & Storage (PPQS), Govt. of India",
        "publish_date": "2014",
        "url": "https://ppqs.gov.in/sites/default/files/pomegranate.pdf",
        "crops": ["pomegranate"],
        "language": "en",
        "type": "pdf",
    },
    {
        "file": "ppqs_ipm_mango.pdf",
        "title": "AESA Based IPM Package - Mango",
        "publisher": "Directorate of Plant Protection, Quarantine & Storage (PPQS), Govt. of India",
        "publish_date": "2014",
        "url": "https://ppqs.gov.in/sites/default/files/mango.pdf",
        "crops": ["mango"],
        "language": "en",
        "type": "pdf",
    },
    {
        "file": "ppqs_ipm_potato.pdf",
        "title": "AESA Based IPM Package - Potato",
        "publisher": "Directorate of Plant Protection, Quarantine & Storage (PPQS), Govt. of India",
        "publish_date": "2014",
        "url": "https://ppqs.gov.in/sites/default/files/potato.pdf",
        "crops": ["potato"],
        "language": "en",
        "type": "pdf",
    },
    {
        "file": "ppqs_ipm_onion.pdf",
        "title": "AESA Based IPM Package - Onion",
        "publisher": "Directorate of Plant Protection, Quarantine & Storage (PPQS), Govt. of India",
        "publish_date": "2014",
        "url": "https://ppqs.gov.in/sites/default/files/onion.pdf",
        "crops": ["onion"],
        "language": "en",
        "type": "pdf",
    },
    # === CIBRC Approved Fungicides / Bio-fungicides ===
    {
        "file": "cibrc_major_uses_fungicides.pdf",
        "title": "Major Uses of Pesticides - Fungicides (CIB&RC Approved)",
        "publisher": "Central Insecticides Board & Registration Committee (CIB&RC), PPQS",
        "publish_date": "2026-09-30",
        "url": "https://ppqs.gov.in/sites/default/files/Fungicide%20MUP%20%20as%20on%2030.09.2026.pdf",
        "crops": [
            "rice", "ragi", "maize", "jowar", "tur", "groundnut", "sugarcane",
            "cotton", "tomato", "chilli", "arecanut", "coconut", "banana",
            "grapes", "pomegranate", "mango", "potato", "onion",
        ],
        "language": "en",
        "type": "pdf",
    },
    {
        "file": "cibrc_major_uses_biofungicides.pdf",
        "title": "Major Uses of Pesticides - Bio-Fungicides (CIB&RC Approved)",
        "publisher": "Central Insecticides Board & Registration Committee (CIB&RC), PPQS",
        "publish_date": "2026-09-30",
        "url": "https://ppqs.gov.in/sites/default/files/3.%20bio%20fungicides%20MUP%20as%20on%2030.09.2026.pdf",
        "crops": [
            "rice", "ragi", "maize", "jowar", "tur", "groundnut", "sugarcane",
            "cotton", "tomato", "chilli", "arecanut", "coconut", "banana",
            "grapes", "pomegranate", "mango", "potato", "onion",
        ],
        "language": "en",
        "type": "pdf",
    },
    # === ICAR - IIMR (Ragi / Finger Millet & Sorghum) ===
    {
        "file": "icar_iimr_finger_millet_pop.pdf",
        "title": "Recommended Package of Practices - Finger Millet (Ragi)",
        "publisher": "ICAR - Indian Institute of Millets Research (IIMR)",
        "publish_date": "n.d.",
        "url": "https://www.millets.res.in/technologies/1-Recommended_Package_of_Practices-Finger_Millet.pdf",
        "crops": ["ragi"],
        "language": "en",
        "type": "pdf",
    },
    {
        "file": "icar_iimr_finger_millet_brochure.pdf",
        "title": "Finger Millet (Ragi) Production & Protection Brochure",
        "publisher": "ICAR - Indian Institute of Millets Research (IIMR)",
        "publish_date": "n.d.",
        "url": "https://www.millets.res.in/technologies/brochures/Finger_Millet_Brochure.pdf",
        "crops": ["ragi"],
        "language": "en",
        "type": "pdf",
    },
    {
        "file": "icar_iimr_kharif_sorghum_pop.pdf",
        "title": "Recommended Package of Practices - Kharif Sorghum (Jowar)",
        "publisher": "ICAR - Indian Institute of Millets Research (IIMR)",
        "publish_date": "n.d.",
        "url": "https://www.millets.res.in/farmer/Recommended_package_of_Practices_Kharif.pdf",
        "crops": ["jowar"],
        "language": "en",
        "type": "pdf",
    },
    # === TNAU Agritech Portal Disease Pages (HTML -> TXT) ===
    # Ragi
    {
        "file": "tnau_ragi_blast.txt",
        "title": "Ragi Diseases: Blast (Pyricularia grisea)",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/ragi_diseases/crop_prot_crop%20diseases_cereals_ragi_1.html",
        "crops": ["ragi"],
        "language": "en",
        "type": "html",
    },
    {
        "file": "tnau_ragi_leaf_blight.txt",
        "title": "Ragi Diseases: Seedling Blight / Leaf Blight / Leaf Spot",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/ragi_diseases/crop_prot_crop%20diseases_cereals_ragi_2.html",
        "crops": ["ragi"],
        "language": "en",
        "type": "html",
    },
    {
        "file": "tnau_ragi_foot_rot.txt",
        "title": "Ragi Diseases: Foot Rot / Wilt",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/ragi_diseases/crop_prot_crop%20diseases_cereals_ragi_3.html",
        "crops": ["ragi"],
        "language": "en",
        "type": "html",
    },
    {
        "file": "tnau_ragi_downy_mildew.txt",
        "title": "Ragi Diseases: Downy Mildew",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/ragi_diseases/crop_prot_crop%20diseases_cereals_ragi_5.html",
        "crops": ["ragi"],
        "language": "en",
        "type": "html",
    },
    # Rice / Paddy
    {
        "file": "tnau_rice_blast.txt",
        "title": "Rice Diseases: Blast",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/rice_diseases/rice_1.html",
        "crops": ["rice"],
        "language": "en",
        "type": "html",
    },
    {
        "file": "tnau_rice_brown_spot.txt",
        "title": "Rice Diseases: Brown Spot",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/rice_diseases/rice_2.html",
        "crops": ["rice"],
        "language": "en",
        "type": "html",
    },
    {
        "file": "tnau_rice_bacterial_leaf_blight.txt",
        "title": "Rice Diseases: Bacterial Leaf Blight",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/rice_diseases/rice_3.html",
        "crops": ["rice"],
        "language": "en",
        "type": "html",
    },
    {
        "file": "tnau_rice_sheath_blight.txt",
        "title": "Rice Diseases: Sheath Blight",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/rice_diseases/rice_6.html",
        "crops": ["rice"],
        "language": "en",
        "type": "html",
    },
    {
        "file": "tnau_rice_false_smut.txt",
        "title": "Rice Diseases: False Smut",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/rice_diseases/rice_7.html",
        "crops": ["rice"],
        "language": "en",
        "type": "html",
    },
    # Maize
    {
        "file": "tnau_maize_downy_mildew.txt",
        "title": "Maize Diseases: Downy Mildew / Crazy Top",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/maize_disease_new/maize_1.html",
        "crops": ["maize"],
        "language": "en",
        "type": "html",
    },
    {
        "file": "tnau_maize_turcicum_blight.txt",
        "title": "Maize Diseases: Turcicum Leaf Blight",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/maize_disease_new/maize_2.html",
        "crops": ["maize"],
        "language": "en",
        "type": "html",
    },
    {
        "file": "tnau_maize_charcoal_rot.txt",
        "title": "Maize Diseases: Charcoal Rot",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/maize_disease_new/maize_3.html",
        "crops": ["maize"],
        "language": "en",
        "type": "html",
    },
    # Jowar / Sorghum
    {
        "file": "tnau_jowar_downy_mildew.txt",
        "title": "Sorghum (Jowar) Diseases: Downy Mildew",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/sorghum_disease/sorghum_d5.html",
        "crops": ["jowar"],
        "language": "en",
        "type": "html",
    },
    {
        "file": "tnau_jowar_rust.txt",
        "title": "Sorghum (Jowar) Diseases: Rust",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/sorghum_disease/sorghum_d6.html",
        "crops": ["jowar"],
        "language": "en",
        "type": "html",
    },
    {
        "file": "tnau_jowar_grain_mold.txt",
        "title": "Sorghum (Jowar) Diseases: Cereal Grain Molds",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/sorghum_disease/sorghum_d8.html",
        "crops": ["jowar"],
        "language": "en",
        "type": "html",
    },
    # Tur / Redgram
    {
        "file": "tnau_tur_dry_root_rot.txt",
        "title": "Redgram (Tur) Diseases: Dry Root Rot",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/red_gram_disease/red_gram_d3.html",
        "crops": ["tur"],
        "language": "en",
        "type": "html",
    },
    {
        "file": "tnau_tur_fusarium_wilt.txt",
        "title": "Redgram (Tur) Diseases: Fusarium Wilt",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/red_gram_disease/red_gram_d4.html",
        "crops": ["tur"],
        "language": "en",
        "type": "html",
    },
    {
        "file": "tnau_tur_sterility_mosaic.txt",
        "title": "Redgram (Tur) Diseases: Pigeonpea Sterility Mosaic",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/red_gram_disease/red_gram_d6.html",
        "crops": ["tur"],
        "language": "en",
        "type": "html",
    },
    # Groundnut
    {
        "file": "tnau_groundnut_tikka_leaf_spot.txt",
        "title": "Groundnut Diseases: Tikka Leaf Spot",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/groundnut_diseases/groundnut_d1.html",
        "crops": ["groundnut"],
        "language": "en",
        "type": "html",
    },
    {
        "file": "tnau_groundnut_rust.txt",
        "title": "Groundnut Diseases: Rust",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/groundnut_diseases/groundnut_d2.html",
        "crops": ["groundnut"],
        "language": "en",
        "type": "html",
    },
    {
        "file": "tnau_groundnut_collar_rot.txt",
        "title": "Groundnut Diseases: Collar Rot / Root Rot",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/groundnut_diseases/groundnut_d3.html",
        "crops": ["groundnut"],
        "language": "en",
        "type": "html",
    },
    # Sugarcane
    {
        "file": "tnau_sugarcane_smut.txt",
        "title": "Sugarcane Diseases: Smut",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/sugarcane_diseases/sugarcane_d2.html",
        "crops": ["sugarcane"],
        "language": "en",
        "type": "html",
    },
    {
        "file": "tnau_sugarcane_red_rot.txt",
        "title": "Sugarcane Diseases: Red Rot",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/sugarcane_diseases/sugarcane_d4.html",
        "crops": ["sugarcane"],
        "language": "en",
        "type": "html",
    },
    {
        "file": "tnau_sugarcane_wilt.txt",
        "title": "Sugarcane Diseases: Wilt",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/sugarcane_diseases/sugarcane_d6.html",
        "crops": ["sugarcane"],
        "language": "en",
        "type": "html",
    },
    # Cotton
    {
        "file": "tnau_cotton_fusarium_wilt.txt",
        "title": "Cotton Diseases: Fusarium Wilt",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/cotton_diseases/cotton_d1.html",
        "crops": ["cotton"],
        "language": "en",
        "type": "html",
    },
    {
        "file": "tnau_cotton_grey_mildew.txt",
        "title": "Cotton Diseases: Grey or Areolate Mildew",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/cotton_diseases/cotton_d4.html",
        "crops": ["cotton"],
        "language": "en",
        "type": "html",
    },
    {
        "file": "tnau_cotton_bacterial_blight.txt",
        "title": "Cotton Diseases: Bacterial Blight",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/cotton_diseases/cotton_d9.html",
        "crops": ["cotton"],
        "language": "en",
        "type": "html",
    },
    # Tomato
    {
        "file": "tnau_tomato_damping_off.txt",
        "title": "Tomato Diseases: Damping Off",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/tomato_diseases_1.html",
        "crops": ["tomato"],
        "language": "en",
        "type": "html",
    },
    {
        "file": "tnau_tomato_early_blight.txt",
        "title": "Tomato Diseases: Early Blight (Alternaria solani)",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/tomato_diseases_2.html",
        "crops": ["tomato"],
        "language": "en",
        "type": "html",
    },
    {
        "file": "tnau_tomato_fusarium_wilt.txt",
        "title": "Tomato Diseases: Fusarium Wilt",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/tomato_diseases_3.html",
        "crops": ["tomato"],
        "language": "en",
        "type": "html",
    },
    {
        "file": "tnau_tomato_late_blight.txt",
        "title": "Tomato Diseases: Late Blight",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/tomato_diseases_8.html",
        "crops": ["tomato"],
        "language": "en",
        "type": "html",
    },
    # Chilli
    {
        "file": "tnau_chilli_fruit_rot_dieback.txt",
        "title": "Chilli Diseases: Fruit Rot and Die Back",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/chilli_diseases_2.html",
        "crops": ["chilli"],
        "language": "en",
        "type": "html",
    },
    {
        "file": "tnau_chilli_powdery_mildew.txt",
        "title": "Chilli Diseases: Powdery Mildew",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/chilli_diseases_3.html",
        "crops": ["chilli"],
        "language": "en",
        "type": "html",
    },
    {
        "file": "tnau_chilli_leaf_curl.txt",
        "title": "Chilli Diseases: Leaf Curl Virus",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/chilli_diseases_7.html",
        "crops": ["chilli"],
        "language": "en",
        "type": "html",
    },
    # Arecanut
    {
        "file": "tnau_arecanut_anabe_roga.txt",
        "title": "Arecanut Diseases: Foot Rot or Anabe Roga",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/arecanut_diseases_1.html",
        "crops": ["arecanut"],
        "language": "en",
        "type": "html",
    },
    {
        "file": "tnau_arecanut_yellow_leaf.txt",
        "title": "Arecanut Diseases: Yellow Leaf Disease",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/arecanut_diseases_2.html",
        "crops": ["arecanut"],
        "language": "en",
        "type": "html",
    },
    {
        "file": "tnau_arecanut_koleroga.txt",
        "title": "Arecanut Diseases: Mahali / Koleroga / Fruit Rot",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/arecanut_diseases_3.html",
        "crops": ["arecanut"],
        "language": "en",
        "type": "html",
    },
    {
        "file": "tnau_arecanut_bud_rot.txt",
        "title": "Arecanut Diseases: Bud Rot",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/arecanut_diseases_4.html",
        "crops": ["arecanut"],
        "language": "en",
        "type": "html",
    },
    # Coconut
    {
        "file": "tnau_coconut_tanjore_wilt.txt",
        "title": "Coconut Diseases: Tanjore Wilt / Basal Stem End Rot",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/coconut_diseases_1.html",
        "crops": ["coconut"],
        "language": "en",
        "type": "html",
    },
    {
        "file": "tnau_coconut_bud_rot.txt",
        "title": "Coconut Diseases: Bud Rot",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/coconut_diseases_2.html",
        "crops": ["coconut"],
        "language": "en",
        "type": "html",
    },
    {
        "file": "tnau_coconut_leaf_blight.txt",
        "title": "Coconut Diseases: Leaf Blight",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/coconut_diseases_3.html",
        "crops": ["coconut"],
        "language": "en",
        "type": "html",
    },
    # Banana
    {
        "file": "tnau_banana_anthracnose.txt",
        "title": "Banana Diseases: Anthracnose",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/banana_diseases/crop_prot_crop%20diseases_fruiits_banana_1.html",
        "crops": ["banana"],
        "language": "en",
        "type": "html",
    },
    {
        "file": "tnau_banana_bunchy_top.txt",
        "title": "Banana Diseases: Bunchy Top of Banana",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/banana_diseases/crop_prot_crop%20diseases_fruits_banana_3.html",
        "crops": ["banana"],
        "language": "en",
        "type": "html",
    },
    {
        "file": "tnau_banana_panama_wilt.txt",
        "title": "Banana Diseases: Panama Wilt",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/banana_diseases/crop_prot_crop%20diseases_fruits_banana_7.html",
        "crops": ["banana"],
        "language": "en",
        "type": "html",
    },
    # Grapes
    {
        "file": "tnau_grapes_downy_mildew.txt",
        "title": "Grapes Diseases: Downy Mildew",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/grapes_diseases_1.html",
        "crops": ["grapes"],
        "language": "en",
        "type": "html",
    },
    {
        "file": "tnau_grapes_powdery_mildew.txt",
        "title": "Grapes Diseases: Powdery Mildew",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/grapes_diseases_2.html",
        "crops": ["grapes"],
        "language": "en",
        "type": "html",
    },
    {
        "file": "tnau_grapes_anthracnose.txt",
        "title": "Grapes Diseases: Bird's Eye Spot / Anthracnose",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/grapes_diseases_3.html",
        "crops": ["grapes"],
        "language": "en",
        "type": "html",
    },
    # Pomegranate
    {
        "file": "tnau_pomegranate_cercospora.txt",
        "title": "Pomegranate Diseases: Cercospora Fruit Spot",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/pomegranate_1.html",
        "crops": ["pomegranate"],
        "language": "en",
        "type": "html",
    },
    {
        "file": "tnau_pomegranate_blight.txt",
        "title": "Pomegranate Diseases: Leaf Spot or Bacterial Blight",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/pomegranate_2.html",
        "crops": ["pomegranate"],
        "language": "en",
        "type": "html",
    },
    {
        "file": "tnau_pomegranate_alternaria.txt",
        "title": "Pomegranate Diseases: Alternaria Fruit Spot",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/pomegranate_3.html",
        "crops": ["pomegranate"],
        "language": "en",
        "type": "html",
    },
    # Mango
    {
        "file": "tnau_mango_anthracnose.txt",
        "title": "Mango Diseases: Anthracnose",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/mango_1.html",
        "crops": ["mango"],
        "language": "en",
        "type": "html",
    },
    {
        "file": "tnau_mango_powdery_mildew.txt",
        "title": "Mango Diseases: Powdery Mildew",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/mango_2.html",
        "crops": ["mango"],
        "language": "en",
        "type": "html",
    },
    {
        "file": "tnau_mango_malformation.txt",
        "title": "Mango Diseases: Mango Malformation",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/mango_3.html",
        "crops": ["mango"],
        "language": "en",
        "type": "html",
    },
    # Potato
    {
        "file": "tnau_potato_late_blight.txt",
        "title": "Potato Diseases: Late Blight",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/crop_prot_crop%20diseases_veg_potato_1.html",
        "crops": ["potato"],
        "language": "en",
        "type": "html",
    },
    {
        "file": "tnau_potato_early_blight.txt",
        "title": "Potato Diseases: Early Blight",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/crop_prot_crop%20diseases_veg_potato_2.html",
        "crops": ["potato"],
        "language": "en",
        "type": "html",
    },
    {
        "file": "tnau_potato_brown_rot.txt",
        "title": "Potato Diseases: Brown Rot / Bangle Blight",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/crop_prot_crop%20diseases_veg_potato_6.html",
        "crops": ["potato"],
        "language": "en",
        "type": "html",
    },
    # Onion
    {
        "file": "tnau_onion_basal_rot.txt",
        "title": "Onion Diseases: Basal Rot",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/onion_diseases_1.html",
        "crops": ["onion"],
        "language": "en",
        "type": "html",
    },
    {
        "file": "tnau_onion_downy_mildew.txt",
        "title": "Onion Diseases: Downy Mildew",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/onion_diseases_2.html",
        "crops": ["onion"],
        "language": "en",
        "type": "html",
    },
    {
        "file": "tnau_onion_purple_blotch.txt",
        "title": "Onion Diseases: Purple Blotch",
        "publisher": "TNAU Agritech Portal",
        "publish_date": "n.d.",
        "url": "https://agritech.tnau.ac.in/crop_protection/onion_diseases_7.html",
        "crops": ["onion"],
        "language": "en",
        "type": "html",
    },
]

# Known blocked / legacy-font Karnataka sources we tried that need manual English conversion or browser access
KNOWN_BLOCKED_SOURCES = [
    {
        "title": "ICAR-IIHR Horticultural Crop Protection Portal",
        "url": "https://iihr.res.in/",
        "reason": "HTTP 403 Forbidden for automated requests",
    },
    {
        "title": "UAS Dharwad Agriculture Portal",
        "url": "https://uasd.edu/",
        "reason": "Remote host closed connection without response",
    },
    {
        "title": "UAS Bangalore Package of Practices 2025 (Kannada legacy font)",
        "url": "https://www.uasbangalore.edu.in/wp-content/uploads/2026/06/POP-Final-Book-2025.pdf",
        "reason": "Uses legacy non-Unicode Kannada font encoding (Nudi/ASCII glyph mapping) unreadable by pypdf",
    },
]


def extract_clean_html_text(html: str, url: str, title: str) -> str:
    """Extract clean readable main text from an HTML page with BeautifulSoup."""
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "iframe", "nav", "footer"]):
        tag.decompose()

    lines = [line.strip() for line in soup.get_text("\n").splitlines()]
    cleaned: list[str] = []
    # Strip repetitive TNAU portal header navigation lines
    skip_tokens = {
        "TNAU Agritech Portal :: Crop Protection",
        "Home",
        "|",
        "About Us",
        "Success Stories",
        "Farmers Association",
        "Farmers' Innovation",
        "Publications",
        "Contact",
        "Top",
        "Back",
    }
    for line in lines:
        if not line or line in skip_tokens:
            continue
        # Collapse excessive spaces
        line = re.sub(r"\s+", " ", line)
        if line not in skip_tokens:
            cleaned.append(line)

    body = "\n".join(cleaned)
    header = f"Title: {title}\nSource URL: {url}\n\n"
    return header + body + "\n"


def download_with_retry(client: httpx.Client, url: str) -> bytes:
    """Download bytes from a URL with exponential backoff retry."""
    last_err: Exception | None = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            resp = client.get(url, follow_redirects=True, timeout=45.0)
            resp.raise_for_status()
            return resp.content
        except Exception as exc:
            last_err = exc
            if attempt < MAX_RETRIES:
                time.sleep(1.5 * attempt)
    raise RuntimeError(f"Failed after {MAX_RETRIES} attempts: {last_err}")


def main() -> None:
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    today = date.today().isoformat()

    manifest: list[dict[str, Any]] = []
    failed: list[dict[str, str]] = []
    downloaded_count = 0
    skipped_count = 0

    with httpx.Client(headers=HEADERS) as client:
        for idx, item in enumerate(SOURCES_CATALOG, start=1):
            out_path = DOCS_DIR / item["file"]
            if out_path.exists() and out_path.stat().st_size > 200:
                print(f"[{idx}/{len(SOURCES_CATALOG)}] SKIP (exists): {item['file']}")
                skipped_count += 1
                manifest.append({
                    "file": item["file"],
                    "title": item["title"],
                    "publisher": item["publisher"],
                    "publish_date": item["publish_date"],
                    "url": item["url"],
                    "access_date": today,
                    "crops": item["crops"],
                    "language": item["language"],
                })
                continue

            print(f"[{idx}/{len(SOURCES_CATALOG)}] FETCH: {item['url']}")
            try:
                raw = download_with_retry(client, item["url"])
                if item["type"] == "html":
                    text = extract_clean_html_text(
                        raw.decode("utf-8", errors="ignore"),
                        item["url"],
                        item["title"],
                    )
                    if len(text.strip()) < 100:
                        raise RuntimeError("Extracted HTML text too short (<100 chars)")
                    out_path.write_text(text, encoding="utf-8")
                else:
                    if not raw.startswith(b"%PDF"):
                        raise RuntimeError("Downloaded content is not a valid PDF")
                    out_path.write_bytes(raw)

                downloaded_count += 1
                manifest.append({
                    "file": item["file"],
                    "title": item["title"],
                    "publisher": item["publisher"],
                    "publish_date": item["publish_date"],
                    "url": item["url"],
                    "access_date": today,
                    "crops": item["crops"],
                    "language": item["language"],
                })
            except Exception as exc:
                print(f"  ERROR: {exc}")
                failed.append({
                    "file": item["file"],
                    "title": item["title"],
                    "url": item["url"],
                    "reason": str(exc),
                })

            time.sleep(REQUEST_DELAY_SEC)

    SOURCES_FILE.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"\nSaved {len(manifest)} entries to {SOURCES_FILE}")
    print(f"Downloaded: {downloaded_count}, Skipped: {skipped_count}, Failed: {len(failed)}")

    # Coverage report
    crop_docs: dict[str, list[str]] = {}
    for entry in manifest:
        for crop in entry["crops"]:
            crop_docs.setdefault(crop, []).append(entry["file"])

    print("\n=== CROP COVERAGE REPORT ===")
    low_coverage: list[str] = []
    for crop in sorted(crop_docs):
        files = crop_docs[crop]
        print(f"  {crop:14s}: {len(files):2d} docs")
        if len(files) < 2:
            low_coverage.append(crop)

    if low_coverage:
        print(f"WARNING - Crops with <2 sources: {low_coverage}")
    else:
        print("All target crops have >= 2 sources.")

    # Write MANUAL_DOWNLOAD.md for failed or blocked official portals
    all_manual = failed + KNOWN_BLOCKED_SOURCES
    if all_manual:
        lines = [
            "# Manual Download / Blocked Sources",
            "",
            "The following official agricultural sources could not be automatically ingested "
            "(due to bot blocking, connection resets, or legacy non-Unicode Kannada fonts). "
            "The chatbot works cleanly with the verified ingested corpus in `data/docs/`, "
            "and you can optionally place English versions of these into `data/docs/` and re-run `scripts/ingest.py`.",
            "",
        ]
        for entry in all_manual:
            lines.append(f"- **{entry['title']}**: {entry['url']}")
            lines.append(f"  - Reason: {entry['reason']}")
        MANUAL_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"Wrote {MANUAL_FILE}")


if __name__ == "__main__":
    main()
