import json
import os
import requests

# 1. Endpoint officiel APIDAE v002 pour les listes
API_URL = "https://api.apidae-tourisme.com/api/v002/recherche/list-objets-touristiques"
# Compatibilité avec APIDAE_API_KEY et APIDAE_KEY
API_KEY = (os.environ.get("APIDAE_API_KEY") or os.environ.get("APIDAE_KEY") or "").strip()
PROJECT_ID = (os.environ.get("APIDAE_PROJECT_ID") or "").strip()

# 2. Vos 6 sélections d'hébergements du Cantal
CATEGORIES = {
    "hotels": {"id_selection": 188585, "features": []},
    "campings": {"id_selection": 188587, "features": []},
    "chambres_hotes": {"id_selection": 188589, "features": []},
    "gites_etape": {"id_selection": 188586, "features": []},
    "refuges": {"id_selection": 188593, "features": []},
    "villages_vacances": {"id_selection": 188594, "features": []}
}

def clean_html(text):
    if not text:
        return ""
    return text.replace("<br>", "\n").replace("<br/>", "\n")

def get_adresse(obj):
    """Extraction exacte de l'adresse imbriquée en Apidae V002."""
    localisation = obj.get("localisation", {})
    adresse_obj = localisation.get("adresse", {})
    
    lignes = adresse_obj.get("adresse1", "")
    if adresse_obj.get("adresse2"):
        lignes += f", {adresse_obj.get('adresse2')}"
        
    code_postal = adresse_obj.get("codePostal", "")
    commune_data = adresse_obj.get("commune", "")
    commune = commune_data.get("nom", "") if isinstance(commune_data, dict) else commune_data
    
    return f"{lignes} {code_postal} {commune}".strip()

def extract_contacts(obj):
    tel, email, web = "", "", ""
    communications = obj.get("informations", {}).get("moyensCommunication", [])
    if not communications:
        communications = obj.get("moyensCommunication", [])
        
    for contact in communications:
        type_com = contact.get("type", {}).get("id")
        valeur = contact.get("coordonnees", {}).get("fr", "")
        if type_com == 201 and not tel:
            tel = valeur     
        elif type_com == 204 and not email:
            email = valeur 
        elif type_com == 205 and not web:
            web = valeur   
    return tel, email, web

def extract_photo(obj):
    """Extraction de l'URL de l'image principale en Apidae V002."""
    illustrations = obj.get("illustrations", [])
    if isinstance(illustrations, list) and len(illustrations) > 0:
        first_illus = illustrations[0]
        
        trad_fichiers = first_illus.get("traductionFichiers", [])
        if isinstance(trad_fichiers, list) and len(trad_fichiers) > 0:
            return trad_fichiers[0].get("url", "")
            
        if "url" in first_illus:
            return first_illus.get("url", "")
        traduc = first_illus.get("traductionMetadonnees", {})
        if isinstance(traduc, dict) and traduc.get("url"):
            return traduc.get("url", "")
        trad_fr = first_illus.get("traductionFr", {})
        if isinstance(trad_fr, dict) and trad_fr.get("url"):
            return trad_fr.get("url", "")
    return ""

def interroger_apidae(id_selection):
    tous_objets = []
    first = 0
    count = 200  # Limite recommandée par Apidae v002 par page
    headers = {"User-Agent": "Mozilla/5.0"}

    while True:
        query_params = {
            "apiKey": API_KEY,
            "projetId": int(PROJECT_ID) if PROJECT_ID.isdigit() else PROJECT_ID,
            "selectionIds": [int(id_selection)],
            "responseFields": ["@all"],
            "first": first,
            "count": count
        }
        params = {"query": json.dumps(query_params)}
        try:
            response = requests.get(API_URL, params=params, headers=headers, timeout=45)
            if response.status_code != 200:
                print(f"Erreur HTTP {response.status_code} pour la sélection {id_selection}")
                break
            data = response.json()
            objets = data.get("objetsTouristiques", [])
            tous_objets.extend(objets)
            
            num_found = data.get("numFound", 0)
            first += count
            if first >= num_found or not objets:
                break
        except Exception as e:
            print(f"Erreur de connexion : {e}")
            break
            
    return tous_objets

def main():
    if not API_KEY or not PROJECT_ID:
        print("Erreur : Clés manquantes dans les secrets GitHub (APIDAE_API_KEY ou APIDAE_KEY / APIDAE_PROJECT_ID).")
        return

    for name_key, info in CATEGORIES.items():
        print(f"Extraction Apidae V002 -> {name_key}...")
        objets = interroger_apidae(info["id_selection"])
        
        for obj in objets:
            geoloc = obj.get("localisation", {}).get("geolocalisation", {})
            if not geoloc or geoloc.get("valide") is not True:
                continue
                
            geo_json_data = geoloc.get("geoJson", {})
            points = geo_json_data.get("coordinates", [])
            
            if not points or len(points) < 2: 
                continue
                
            nom = obj.get("nom", {}).get("libelleFr", "")
            desc = obj.get("presentation", {}).get("descriptifCourt", {}).get("libelleFr", "")
            adresse = get_adresse(obj)
            tel, email, web = extract_contacts(obj)
            photo = extract_photo(obj)
            
            feature = {
                "type": "Feature",
                "geometry": {
                    "type": "Point",
                    "coordinates": [float(points[0]), float(points[1])]
                },
                "properties": {
                    "nom": nom,
                    "name": nom,
                    "description": clean_html(desc),
                    "adresse": adresse,
                    "telephone": tel,
                    "email": email,
                    "site_web": web,
                    "photo": photo
                }
            }
            info["features"].append(feature)
            
        filename = f"{name_key}.geojson"
        geojson_output = {"type": "FeatureCollection", "features": info["features"]}
        with open(filename, "w", encoding="utf-8") as f:
            json.dump(geojson_output, f, ensure_ascii=False, indent=4)
        print(f"Fichier créé : {filename} ({len(info['features'])} objets).")

if __name__ == "__main__":
    main()
