"""Rebuild the independent POSHIKA reference catalogue from USDA SR Legacy CSV files.

Data: USDA FoodData Central SR Legacy (April 2018), CC0 1.0.
https://fdc.nal.usda.gov/download-datasets/
This selection was manually curated from the USDA descriptions, not copied from
a consumer website. IDs are exact source records; no value or recipe is invented.
"""
import argparse, csv, hashlib, math, re, zipfile, io
from pathlib import Path
from collections import Counter, defaultdict

# Grouped source IDs reviewed against food.csv. Deliberately exclude branded
# products and culturally non-equivalent proxies from Indian-food aliases.
GROUPS = {
    "Grains and flour": """167724 168871 168872 168873 168874 168917 168875 168893 168901 168902 168910 168927 168930 168931 168932 168933 168943 168944 169702 169703 169704 169706 169705 169714 169716 169717 169738 169756 169757 169758 169761 170283 170284 170285 170286 170290 170682 170683 170685 170686 170687 172023 168898 173904 173905 171661 171662 174288""",
    "Pulses and soya": """168395 168405 168406 168427 168428 168460 168461 169137 169138 169213 169221 169224 169282 169283 169284 169957 172420 172429 172428 172436 172437 172441 172448 172449 172451 172475 172476 173734 173735 173740 173744 173756 173758 174256 174270 174284 174290 174291 174300 175202 175203""",
    "Fruits": """167746 167762 167763 167765 167776 168153 168155 168162 168164 168165 168177 168191 168193 168194 168201 168202 168203 168204 168211 169097 169118 169124 169134 169910 169917 169926 169928 169949 171688 171689 171691 171697 171705 171711 171725 171726 173021 173044 173045 173944 173945 174665 174682 174683 174687""",
    "Vegetables": """168385 168391 168392 168393 168394 168409 168414 168415 168416 168417 168426 168430 168434 168437 168448 168449 168451 168452 168462 168463 168482 168483 168484 168568 168580 169145 169146 169202 169225 169228 169229 169230 169231 169232 169233 169242 169243 169246 169250 169251 169252 169253 169255 169256 169257 169260 169261 169276 169291 169292 169383 169385 169967 169975 169976 169977 169978 169986 169988 169989 169997 170000 170001 170005 170008 170026 170033 170050 170058 170093 170096 170108 170110 170379 170393 170394 170397 170419 170420 170427 170428 170438 170440 170456 170457 170465 170483 170484""",
    "Nuts and seeds": """168591 169412 169414 170149 170150 170151 170152 170158 170162 170169 170172 170174 170184 170185 170187 170188 170189 170554 170556 170557 170562 170563 170567 170568 170571 170572 170579 170580 172430 173806 175258""",
    "Dairy and eggs": """170845 170846 170847 170851 170886 170887 171248 171280 171284 171287 171314 172179 172182 172183 172184 172185 172186 172187 172205 172217 173414 173417 173420 173423 173424 173430 173432""",
    "Meat, poultry and seafood": """171078 171098 171474 171477 171478 171496 171952 171955 171956 171970 171971 171982 171998 172006 172373 172375 172377 172385 172387 172388 172389 172391 172392 172393 172544 173612 173625 173627 173632 173686 173714 174182 174183 174185 174186 174210 174223 174370 175119 175120 175139 175165 175166 175167 175168 175176 175177 175179 175180""",
    "Oils spices and seasonings": """168820 168833 169640 169655 170919 170921 170922 170923 170926 170929 170931 171013 171016 171017 171025 171029 171319 171320 171321 171323 171324 171326 171329 171410 171411 171412 171413 172231 172336 172337 172338 173468 173474 173475""",
    "Breads and snacks": """171844 171845 172688 172689 174075 174077 174924 174925 171838 171856 172746 172749 174981 174982 167549 167551 167552 167959 167960 169677 169861 170246 170649 174805 167555 170249 174971 172736""",
    "Sweets and drinks": """167572 167573 167575 167585 168809 169098 169641 170271 170272 170273 170645 171889 171890 171893 171917 171946 173227 173933 174120 174130 174156 174851 174852""",
}
# User-facing aliases; keep the actual description as the canonical name.
# No alias maps a foreign dish or ingredient to an unrelated Indian food.
ALIASES = {
169705:"whole dry oats|oat grain",173904:"oats|dry oats|raw oats|rolled oats|quick oats",173905:"oats|cooked oats|oatmeal cooked|oats cooked in water",
168893:"atta|whole wheat flour|wheat flour",169761:"maida|all purpose flour|refined wheat flour",168933:"rava|suji|sooji|semolina",174288:"besan|gram flour|chickpea flour",
169756:"raw white rice|uncooked white rice|dry white rice|raw rice",169757:"white rice cooked without salt|cooked long grain white rice",169703:"raw brown rice|uncooked brown rice",169704:"cooked brown rice|brown rice cooked",169758:"raw parboiled rice|dry parboiled rice",169714:"white rice flour|rice flour",168898:"brown rice flour",169716:"jowar|sorghum grain",168943:"jowar flour|sorghum flour",169717:"sabudana|dry tapioca pearls",170284:"raw pearl barley",170285:"cooked pearl barley",168874:"raw quinoa|dry quinoa",168917:"cooked quinoa",169702:"raw millet|dry millet",168871:"cooked millet",170682:"raw amaranth grain|rajgira grain raw",170683:"cooked amaranth grain",
174256:"raw mung beans|dry mung beans|raw whole moong|dry green gram",172420:"raw lentils|dry lentils",174284:"raw red lentils|dry red lentils|dry masoor dal",173756:"raw chickpeas|dry chickpeas|raw kabuli chana",173758:"raw cowpeas|dry cowpeas|raw lobia",174270:"raw soybeans|dry soybeans",173744:"raw red kidney beans|dry rajma",172436:"raw whole pigeon peas|raw whole red gram",172437:"boiled whole pigeon peas|cooked whole red gram",169957:"raw mung bean sprouts|raw moong sprouts",172475:"firm tofu|raw firm tofu",172476:"regular tofu|raw tofu",174290:"extra firm tofu",172428:"dry split peas|raw green split peas",
173944:"banana|banana fruit",169910:"mango|mango fruit",169926:"papaya",167765:"watermelon",167762:"strawberry|strawberries",171711:"blueberry|blueberries",169097:"orange|oranges",169124:"pineapple",169134:"pomegranate",173044:"guava",169118:"pear",171688:"apple with skin|raw apple with skin|raw apple",171689:"apple without skin|peeled apple|raw apple",174683:"grapes|seedless grapes",171705:"avocado",168191:"medjool dates",171726:"deglet noor dates",168164:"golden raisins",168165:"black raisins|dark raisins",167763:"tamarind|imli",174687:"jackfruit fruit",171725:"bullock's heart",168153:"kiwi|green kiwi",169949:"plum|plums",169928:"peach",173021:"figs|fresh figs",174665:"dried figs",168155:"lime",167746:"lemon without peel",
170026:"raw potato|raw aloo",170440:"boiled peeled potato|boiled potato without skin",170393:"raw carrot|carrot raw",170394:"boiled carrot|cooked carrot",168409:"raw cucumber with peel|cucumber",169225:"peeled cucumber",168462:"raw spinach|raw palak",168463:"boiled spinach|cooked palak",169975:"raw cabbage",169976:"boiled cabbage",169986:"raw cauliflower|raw gobi",170397:"boiled cauliflower",170379:"raw broccoli",169967:"boiled broccoli",169260:"raw okra|raw bhindi|raw ladyfinger",169261:"boiled okra",169228:"raw brinjal|raw eggplant|raw baingan",169229:"boiled eggplant|boiled brinjal",169232:"raw bottle gourd|raw lauki",169233:"boiled bottle gourd|boiled lauki",168393:"raw bitter gourd|raw karela",168394:"boiled bitter gourd|boiled karela",168414:"raw towel gourd",168415:"boiled towel gourd",168416:"raw drumstick leaves|raw moringa leaves",168417:"boiled moringa leaves",170483:"raw drumstick pods|raw moringa pods",170484:"boiled drumstick pods",168385:"raw amaranth leaves",169202:"boiled amaranth leaves",169145:"raw beetroot",169146:"boiled beetroot",170419:"raw green peas",170420:"boiled green peas",170000:"raw onion",170001:"boiled onion",169230:"raw garlic|garlic",169231:"raw ginger|ginger",169997:"fresh coriander leaves|cilantro|coriander leaves",170108:"raw red capsicum|red bell pepper",170427:"raw green capsicum|green bell pepper",169383:"raw yellow capsicum|yellow bell pepper",170457:"raw red tomato",170456:"raw green tomato",170050:"cooked ripe tomato",168448:"raw pumpkin",168449:"boiled pumpkin",168482:"raw sweet potato",168484:"boiled sweet potato",169251:"raw white mushrooms|raw button mushrooms",169252:"boiled white mushrooms|boiled button mushrooms",168580:"raw oyster mushrooms",169242:"raw shiitake mushrooms",169250:"raw lotus root",168430:"boiled lotus root",
170567:"almonds|badam",170158:"dry roasted almonds",170162:"raw cashews|cashews|kaju",170571:"dry roasted cashews",170184:"raw pistachios|pistachios|pista",170187:"english walnuts|walnuts|akhrot",172430:"raw peanuts|raw groundnuts",173806:"dry roasted unsalted peanuts",170169:"fresh coconut meat|raw coconut",170172:"raw coconut milk",170174:"coconut water",170150:"sesame seeds|til",169414:"flaxseed|flax seeds|alsi",170554:"chia seeds",170556:"dried pumpkin seed kernels",170562:"dried sunflower kernels",168591:"raw lotus seeds",170149:"dried lotus seeds",
172217:"whole cows milk 3.25 percent|whole cow milk",171280:"USDA buffalo milk|buffalo milk fluid",172205:"2 percent milk",173432:"skim milk|nonfat milk",171284:"plain whole milk yogurt|whole milk yoghurt",170886:"plain low fat yogurt|low fat yoghurt",170887:"plain skim milk yogurt",171287:"raw whole egg",173424:"boiled egg|hard boiled egg",172183:"raw egg white|egg white",172184:"raw egg yolk|egg yolk",172185:"generic cooked omelet|generic cooked omelette",172187:"generic scrambled eggs",172186:"poached egg",171314:"ghee|clarified butter",173430:"unsalted butter",173414:"cheddar cheese",170845:"whole milk mozzarella",172179:"US style creamed cottage cheese",173420:"feta cheese",
171477:"roasted skinless chicken breast|roasted chicken breast meat",171478:"stewed chicken breast meat",171474:"raw chicken breast with skin",173627:"raw skinless chicken thigh meat",172388:"roasted skinless chicken thigh",172373:"raw chicken drumstick with skin",172375:"fried chicken drumstick meat",171952:"raw carp",174185:"cooked carp",175176:"raw tilapia",175177:"cooked tilapia",175119:"raw atlantic mackerel",175120:"cooked atlantic mackerel",174182:"raw european anchovy",175179:"raw shrimp",175180:"cooked shrimp",175167:"raw farmed atlantic salmon",175168:"cooked farmed atlantic salmon",174370:"raw ground lamb",172544:"broiled ground lamb",
169655:"white sugar|granulated sugar",168833:"brown sugar",169640:"honey",172231:"turmeric powder|haldi",170923:"cumin seeds|jeera",170922:"coriander seeds|dhania seeds",170919:"cardamom|elaichi",171320:"ground cinnamon|cinnamon powder",171321:"ground cloves",171323:"fennel seeds|saunf",171324:"fenugreek seeds|methi seeds",170931:"black pepper",170929:"ground mustard seed",171319:"chili powder (usda spice blend)",171410:"peanut oil|groundnut oil",171412:"coconut oil",171413:"olive oil",171016:"sesame oil",172337:"mustard oil",171013:"rice bran oil",171411:"soybean oil",172336:"canola oil",173468:"table salt",173475:"fresh spearmint",
171844:"commercial plain roti|commercial chapati",174075:"commercial frozen whole wheat roti",171845:"commercial plain naan",174077:"commercial whole wheat naan",174924:"commercial white bread|white bread",172688:"commercial whole wheat bread|whole wheat bread",170246:"unsalted air popped popcorn|air popped popcorn",169861:"unsalted oil popped popcorn",169677:"salted plain potato chips",170649:"unsalted plain potato chips",167575:"generic vanilla ice cream|vanilla ice cream",168809:"generic chocolate ice cream|chocolate ice cream",170273:"dark chocolate 70 to 85 percent",170272:"dark chocolate 60 to 69 percent",170271:"dark chocolate 45 to 59 percent",171890:"plain brewed coffee|black coffee",173227:"plain brewed black tea|black tea",171917:"plain brewed green tea|green tea",174852:"generic regular cola|regular cola",169098:"raw orange juice",173933:"unsweetened apple juice",
}
# SR Legacy IDs, exact USDA units. Total sugar only, never inferred added sugar.
NUTRIENTS = {"1008":("calories_kcal","KCAL"),"1003":("protein_g","G"),"1005":("carbohydrates_g","G"),"1004":("fat_g","G"),"1079":("fibre_g","G"),"1093":("sodium_mg","MG"),"2000":("total_sugars_g","G"),"1258":("saturated_fat_g","G")}
FIELDNAMES = ["food_id","food_name","aliases","category","preparation_state","reference_g",*[x[0] for x in NUTRIENTS.values()],"carb_basis","source_identifier","source_url","evidence_type"]
def build(archive, output):
    selected = {i:group for group, ids in GROUPS.items() for i in ids.split()}
    if len(selected)!=sum(len(ids.split()) for ids in GROUPS.values()):
        raise ValueError("duplicate curated FDC ID")
    with zipfile.ZipFile(archive) as z:
        def rows(name):
            entries=[n for n in z.namelist() if n.endswith("/"+name) or n==name]
            if len(entries)!=1: raise ValueError(f"missing/ambiguous table {name}")
            with z.open(entries[0]) as fh:
                yield from csv.DictReader(io.TextIOWrapper(fh, encoding="utf-8-sig"))
        units={r["id"]:r["unit_name"] for r in rows("nutrient.csv")}
        for ident,(_,unit) in NUTRIENTS.items():
            if units.get(ident)!=unit: raise ValueError(f"unexpected nutrient unit {ident}")
        foods={r["fdc_id"]:r for r in rows("food.csv") if r["fdc_id"] in selected}
        if set(foods)!=set(selected): raise ValueError(f"missing IDs: {set(selected)-set(foods)}")
        values=defaultdict(dict)
        for r in rows("food_nutrient.csv"):
            ident, nutrient = r["fdc_id"],r["nutrient_id"]
            if ident not in selected or nutrient not in NUTRIENTS: continue
            v=r["amount"]
            if not v: continue
            n=float(v)
            if n<0 or not math.isfinite(n): raise ValueError(f"bad nutrient {ident} {nutrient}")
            k=NUTRIENTS[nutrient][0]
            if k in values[ident] and values[ident][k]!=v:
                if float(values[ident][k])!=n: raise ValueError(f"conflicting nutrient: {ident} {k}")
            values[ident][k]=v
    output.parent.mkdir(parents=True,exist_ok=True)
    with output.open("w",newline="",encoding="utf-8") as f:
        writer=csv.DictWriter(f,fieldnames=FIELDNAMES,lineterminator="\n")
        writer.writeheader()
        for ident,group in selected.items():
            food=foods[ident]
            if food["data_type"]!="sr_legacy_food": raise ValueError("not SR Legacy")
            description=food["description"]
            if not values[ident].get("calories_kcal"): raise ValueError(f"no energy field {ident}")
            writer.writerow({"food_id":"FDC-"+ident,"food_name":description,"aliases":ALIASES.get(int(ident),""),"category":group,"preparation_state":description,"reference_g":100,**values[ident],"carb_basis":"Carbohydrate by difference (includes dietary fibre)","source_identifier":"FDC "+ident,"source_url":f"https://fdc.nal.usda.gov/food-details/{ident}/nutrients","evidence_type":"USDA SR Legacy reference composition (April 2018)"})
        # IFCT 2017 L003 (ICMR-NIN), original published Tables 1, 5 and 7.
        # Table 1 p.57: 1278 kJ, protein 18.86 g, available CHO 2.41 g,
        # total fat 24.78 g; fibre blank. Table 5 p.184: sodium 18.04 mg.
        # Table 7 p.260: total saturated fatty acids 8851 mg (=8.851 g).
        # Table 6 p.224 free sugars (11.57 g) and available CHO (12.01 g)
        # conflict with Table 1 CHO (2.41 g), so do not assign total sugars.
        writer.writerow({
            "food_id":"IFCT-L003", "food_name":"Paneer",
            "aliases":"plain paneer|indian paneer|uncooked paneer|raw paneer|chhena|paalavirugudu|panner",
            "category":"Dairy and eggs", "preparation_state":"Plain paneer as listed in IFCT 2017 (not a cooked recipe)",
            "reference_g":100, "calories_kcal":round(1278/4.184,3),
            "protein_g":18.86, "carbohydrates_g":2.41, "fat_g":24.78,
            "fibre_g":"", "sodium_mg":18.04, "total_sugars_g":"",
            "saturated_fat_g":8.851,
            "carb_basis":"Available carbohydrate by difference (IFCT Table 1)",
            "source_identifier":"IFCT 2017 L003",
            "source_url":"https://www.nin.res.in/ebooks/IFCT2017_16122024.pdf#page=57",
            "evidence_type":"ICMR-NIN IFCT 2017 regional mean (6 regions); PDF pp. 57, 184, 260; sugar withheld due to Table 6 inconsistency",
        })
    print(f"{len(selected)+1} source-specific entries ({len(selected)} USDA + 1 IFCT); {dict(Counter(selected.values())+Counter({'Dairy and eggs':1}))}")
    print("archive SHA256", hashlib.sha256(archive.read_bytes()).hexdigest())
if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("archive",type=Path)
    ap.add_argument("--output",type=Path, default=Path(__file__).resolve().parents[1]/"datasets"/"chatbot_food_knowledge.csv")
    args=ap.parse_args()
    build(args.archive,args.output)
