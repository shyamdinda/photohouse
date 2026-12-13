"""
PhotoHouse categori/es: the ONE place to add or remove a category.

To switch a category on, put its key into ACTIVE (below).
To make a brand new category, copy one block, change the key and the texts, and add the key to ACTIVE.

Rules for a category key: only small English letters and hyphens, like "modern-house".
The key becomes the folder name and the web address (photohouse.cc/modern-house.html).

Each category has:
  name      title shown on the site
  label     (optional) the word used inside sentences on the site, like "festive" (default: the name in small letters)
  short     one line shown under the title
  long      a short paragraph about the collection (good for Google and AdSense, keep it honest and original)
  subjects  list of (file-name-word, description of the scene)      -> the main idea of each picture
  variants  list of (file-name-word, light/color phrase)            -> subject x variant = many different pictures
  extras    small extra phrases, one is picked at random
  angles    (optional) camera ideas; one is picked at random for each picture
  styles    (optional) different looks; one is picked at random (if missing, "suffix" is used)
  suffix    quality words added at the end of every prompt
Never mention real brands, logos, people or text in the descriptions.
"""

# Categories that are switched on. The order here is the order in the site menu.
ACTIVE = ["nature", "space", "christmas-new-year"]

CATEGORIES = {
    # ------------------------------------------------------------------ nature
    "nature": {
        "name": "Nature",
        "short": "Mountains, forests, oceans and weather, painted by AI.",
        "long": (
            "Our nature wallpapers bring the outdoors to your screen: quiet pine forests in morning fog, "
            "alpine lakes that mirror the mountains, waterfalls, coastlines, deserts and wide green valleys. "
            "Every picture is created with AI image tools, then sized for modern phones and desktop monitors. "
            "Phone wallpapers use a tall 9:16 shape, and desktop wallpapers use a wide 16:9 shape, so they fit "
            "your screen without ugly cropping. Pick a scene that matches your mood, tap download and set it as your background."
        ),
        "subjects": [
            ("misty-pine-forest", "misty pine forest with tall dark conifers rising into soft fog, mossy forest floor"),
            ("alpine-lake", "alpine lake with a perfect mirror reflection of snow-capped peaks, wildflowers and smooth rocks in the foreground"),
            ("tropical-waterfall", "towering waterfall in a lush emerald tropical canyon, silky flowing water, giant ferns and thick moss"),
            ("autumn-forest-path", "winding path through a maple forest, red, orange and golden leaves covering the trail"),
            ("coastal-cliffs", "rocky coastal cliffs with powerful waves crashing against dark rocks and white spray"),
            ("mountain-valley", "wide mountain valley with a river winding through green meadows and layered ridges"),
            ("desert-dunes", "sweeping desert sand dunes with elegant wind-carved ripples and clean curves"),
            ("bamboo-forest", "dense bamboo forest with tall green stalks and a quiet winding path"),
            ("rolling-hills", "rolling green hills covered with wildflowers and a gentle winding trail"),
            ("frozen-lake", "frozen lake with clear cracked ice and a snow-covered pine forest on the shore"),
            ("tropical-beach", "secluded tropical beach with turquoise water, white sand and leaning palm trees"),
            ("glacier-valley", "rugged glacier valley with an ice-blue lake and jagged mountains"),
            ("lavender-field", "endless blooming lavender field with rows leading toward distant hills"),
            ("canyon-river", "deep red rock canyon with a calm turquoise river winding below"),
            ("wildflower-closeup", "macro close-up of wildflowers in a meadow with soft blurred hills behind"),
            ("dewdrop-leaves", "macro close-up of fresh green leaves covered in sparkling dewdrops"),
            ("rice-terraces", "stepped rice terraces curving along a green hillside with a small stream"),
            ("cherry-blossom-lane", "quiet lane lined with blooming cherry blossom trees and fallen petals"),
            ("volcano-glow", "distant volcano with a faint glow under a dramatic sky and dark rocky ground"),
            ("forest-stream", "clear forest stream flowing over smooth stones, sunlight through the leaves"),
            ("autumn-lake", "calm lake surrounded by colorful autumn trees with a mirror reflection"),
            ("foggy-ridges", "many layers of mountain ridges fading into fog, each ridge a different shade"),
            ("ocean-wave", "close view of a glassy turquoise ocean wave curling just before it breaks"),
            ("giant-sequoias", "giant ancient sequoia trees with light beams and soft mist at the base"),
            ("sea-stacks", "dramatic sea stacks rising from calm water along a rugged coast"),
            ("rainy-forest", "rain falling on a dense green forest with glistening leaves and soft mist"),
            ("cloud-sea-peaks", "mountain peaks rising above a sea of clouds"),
            ("wheat-field", "golden wheat field swaying in the wind with a single winding path"),
            ("coral-reef", "colorful coral reef underwater with rays of sunlight from above"),
            ("moss-covered-rocks", "ancient moss-covered rocks and ferns in a quiet green woodland"),
            ("island-lagoon", "tiny green island in a clear turquoise lagoon seen from above"),
        ],
        "variants": [
            ("sunrise", "soft pink and orange sunrise light"),
            ("golden-hour", "warm golden hour sunlight with long soft shadows"),
            ("misty-morning", "soft diffused morning light with drifting mist"),
            ("blue-hour", "calm blue hour twilight with a glowing horizon"),
            ("sunset", "vivid sunset with dramatic orange and purple clouds"),
            ("overcast", "soft moody overcast light with rich muted colors"),
            ("moonlight", "gentle moonlight under a clear starry sky"),
            ("storm-light", "dramatic storm clouds breaking with rays of light"),
            ("after-rain", "fresh after rain with wet glistening surfaces and clearing clouds"),
            ("winter-frost", "crisp winter frost with cold blue light"),
            ("spring-bloom", "bright spring light with fresh green growth"),
            ("autumn-gold", "rich autumn colors with warm low light"),
            ("starry-night", "clear night sky full of stars"),
            ("hazy-summer", "warm hazy summer light with a soft glow"),
        ],
        "extras": ["peaceful and serene", "majestic and awe-inspiring", "quiet and dreamy", "fresh and vibrant"],
        # A different camera idea for each picture (optional)
        "angles": [
            "wide establishing shot", "low angle close to the ground", "aerial drone view",
            "telephoto compression with layered depth", "symmetrical centered framing",
            "strong foreground leading lines", "intimate close framing",
        ],
        # A different look for each picture (optional). One is picked at random.
        "styles": [
            "photorealistic, ultra detailed, sharp focus, rich natural colors, 8k wallpaper",
            "cinematic film look with subtle grain, ultra detailed, 8k wallpaper",
            "soft painterly digital art with rich brush texture, ultra detailed, 8k wallpaper",
            "minimalist clean composition with large calm areas and soft colors, ultra detailed, 8k wallpaper",
            "dramatic high contrast landscape photograph, ultra detailed, 8k wallpaper",
        ],
        "suffix": "photorealistic, ultra detailed, sharp focus, rich natural colors, 8k wallpaper",
    },
    # ------------------------------------------------------------------- space
    "space": {
        "name": "Space",
        "short": "Nebulae, planets and night skies, painted by AI.",
        "long": (
            "Our space wallpapers show nebulae, ringed planets, galaxies, comets and star-filled night skies. "
            "The images are created with AI image tools and imagine how the universe could look, with deep colors "
            "that look especially good on dark mode and OLED phone screens. Phone wallpapers use a tall 9:16 shape "
            "and desktop wallpapers use a wide 16:9 shape. All downloads are free for personal use."
        ),
        "subjects": [
            ("pillar-nebula", "towering pillar of cosmic gas and dust in a nebula, wispy glowing structures lit from within"),
            ("ringed-planet", "giant ringed gas planet with sharp detailed rings rising above a barren cratered moon"),
            ("milky-way-ridge", "Milky Way galaxy arching over a silhouetted mountain ridge with glowing dust lanes"),
            ("spiral-galaxy", "spiral galaxy with a bright glowing core, curling arms and dark dust lanes"),
            ("planet-horizon", "curved horizon of a blue planet seen from orbit with a thin glowing atmosphere"),
            ("black-hole", "black hole with a glowing accretion disk and strong gravitational lensing"),
            ("twin-moons", "alien ocean world with two large moons hanging low over calm dark water"),
            ("star-cluster", "dense glittering star cluster with colorful stars of many sizes"),
            ("aurora-planet", "planet with shimmering auroras over its poles seen from a nearby moon"),
            ("comet-sky", "bright comet with a long ion tail crossing a deep starry sky"),
            ("crescent-planet", "crescent planet lit by a distant sun with a delicate atmospheric glow"),
            ("supernova-remnant", "expanding supernova remnant with delicate filaments of glowing gas"),
            ("earthrise", "view of a blue planet rising above a gray cratered lunar surface"),
            ("mars-canyon", "vast red canyon on a rust-colored alien planet under a thin pink sky"),
            ("asteroid-field", "drifting field of rocky asteroids lit from one side with a glowing planet behind"),
            ("star-trails", "long exposure star trails circling above a calm dark landscape"),
            ("saturn-rings", "close view of a ringed planet with fine detailed ice rings and soft shadows"),
            ("galaxy-collision", "two galaxies colliding with streams of stars and glowing gas"),
            ("pulsar-beams", "pulsar with two narrow beams of light sweeping through a dark star field"),
            ("total-eclipse", "total solar eclipse with a glowing corona over a dark sky"),
            ("meteor-shower", "meteor shower streaking across a deep starry sky above silhouetted hills"),
            ("ice-moon-geysers", "frozen moon with geysers of ice crystals rising into space, a giant planet in the sky"),
            ("binary-sunset", "alien landscape with two suns setting over a barren plain"),
            ("cosmic-web", "vast cosmic web of glowing filaments with tiny galaxies along the strands"),
            ("nebula-clouds", "soft billowing clouds of colorful gas with bright young stars inside"),
            ("alien-ocean-world", "alien world covered in a calm ocean under a huge glowing planet"),
        ],
        "variants": [
            ("blue-teal", "deep blue and teal colors"),
            ("violet-magenta", "rich violet and magenta colors"),
            ("gold-amber", "warm gold and amber tones"),
            ("emerald", "emerald green and cyan hues"),
            ("crimson", "crimson and deep orange glow"),
            ("icy-white", "icy white and pale blue tones"),
            ("purple-pink", "soft purple and pink colors"),
            ("rose-gold", "rose gold and soft pink tones"),
            ("turquoise", "turquoise and teal glow with white highlights"),
            ("indigo", "deep indigo and midnight blue"),
            ("sunset-orange", "fiery orange and magenta glow"),
        ],
        "extras": ["thousands of sharp stars", "subtle cosmic dust", "faint distant galaxies", "gentle star glow"],
        "angles": [
            "wide field view", "close-up detail", "symmetrical centered framing",
            "diagonal composition with strong depth", "small foreground silhouette for scale",
        ],
        "styles": [
            "cinematic space photography, ultra detailed, 8k wallpaper",
            "high contrast astrophotography, ultra detailed, 8k wallpaper",
            "science fiction concept art, ultra detailed, 8k wallpaper",
            "minimalist space illustration with smooth color gradients, 8k wallpaper",
            "soft dreamy digital painting of space, ultra detailed, 8k wallpaper",
        ],
        "suffix": "cinematic space photography, ultra detailed, 8k wallpaper",
    },
    # --------------------------------------------------- christmas and new year
    "christmas-new-year": {
        "name": "Christmas & New Year",
        "label": "festive",
        "short": "Cozy winter holiday scenes and New Year lights, created by AI.",
        "long": (
            "Our Christmas and New Year wallpapers bring the holiday mood to your screen: snowy cabins with glowing "
            "windows, decorated trees by the fireplace, twinkling lights, golden ornaments, winter villages and "
            "midnight fireworks. The pictures are created with AI image tools and sized for phones and desktop "
            "monitors. Phone wallpapers use a tall 9:16 shape and desktop wallpapers use a wide 16:9 shape. "
            "Download your favorite for free and set it as your festive background."
        ),
        "subjects": [
            ("snowy-cabin", "cozy wooden cabin in a snowy forest with warm glowing windows and a decorated pine tree outside"),
            ("christmas-tree-fireplace", "beautifully decorated Christmas tree beside a warm crackling fireplace in a cozy living room"),
            ("winter-village", "small snowy village at dusk with glowing lights, smoke rising from chimneys and softly falling snow"),
            ("ornaments-closeup", "close-up of glass Christmas ornaments hanging on a pine branch with warm blurred lights behind"),
            ("string-lights", "glowing warm string lights creating soft golden bokeh on a dark background"),
            ("snowy-pine-night", "snow-covered pine forest at night under a starry sky with a faint glow of northern lights"),
            ("gift-boxes", "stack of wrapped gift boxes with ribbons under a decorated tree with soft lights"),
            ("candles-and-pine", "candles and pine branches with red berries on a rustic wooden table"),
            ("snowflake-macro", "macro photo of a delicate snowflake crystal on a deep blue background"),
            ("gingerbread-house", "decorated gingerbread house with icing and candy standing in a snowy scene"),
            ("christmas-wreath", "festive pine wreath with a red ribbon and berries on a rustic wooden door"),
            ("snowy-street-lights", "snowy street lined with trees wrapped in warm white lights at dusk"),
            ("fireworks-city", "colorful fireworks bursting over a city skyline at midnight with reflections on the water"),
            ("golden-sparklers", "bright golden sparkler trails glowing in the dark"),
            ("champagne-bubbles", "two champagne glasses with golden bubbles and glittering blurred lights behind"),
            ("golden-confetti", "falling golden and silver confetti on a deep dark background"),
            ("sky-lanterns", "hundreds of glowing lanterns rising into a dark night sky"),
        ],
        "variants": [
            ("warm-gold", "warm golden glow"),
            ("red-gold", "rich red and gold tones"),
            ("silver-blue", "cool silver and icy blue tones"),
            ("emerald-red", "deep emerald green and red colors"),
            ("midnight-blue", "deep midnight blue with warm lights"),
            ("soft-white", "soft white and cream tones"),
            ("candlelight", "soft flickering candlelight"),
        ],
        "extras": ["cozy and magical", "calm and peaceful", "festive and joyful", "elegant and minimal"],
        "angles": [
            "wide establishing shot", "close-up detail with soft blurred background", "symmetrical centered framing",
            "low angle looking up", "soft focus foreground",
        ],
        "styles": [
            "photorealistic, ultra detailed, warm cinematic lighting, no text, 8k wallpaper",
            "soft painterly digital art, ultra detailed, no text, 8k wallpaper",
            "minimalist clean composition with soft colors, no text, 8k wallpaper",
            "cinematic film look with gentle grain, ultra detailed, no text, 8k wallpaper",
        ],
        "suffix": "photorealistic, ultra detailed, warm cinematic lighting, no text, 8k wallpaper",
    },
    # ------------------------------------------------------------- modern house
    "modern-house": {
        "name": "Modern House",
        "short": "Modern architecture and calm interiors, designed by AI.",
        "long": (
            "Our modern house wallpapers collect clean architecture and calm interiors: glass villas, minimalist "
            "concrete homes, cabins in the mountains, pool terraces and bright living rooms. The pictures are created "
            "with AI image tools and are meant as design inspiration and as quiet, tidy backgrounds for your phone or "
            "desktop. Phone wallpapers use a tall 9:16 shape and desktop wallpapers use a wide 16:9 shape."
        ),
        "subjects": [
            ("glass-villa", "modern glass villa with floor-to-ceiling windows, flat roof and clean lines"),
            ("concrete-house", "minimalist concrete house with simple geometric shapes and wooden details"),
            ("infinity-pool-house", "modern house with an infinity pool terrace overlooking the landscape"),
            ("mountain-cabin", "modern timber and glass cabin in the mountains with a large deck"),
            ("lakeside-home", "contemporary lakeside home with a wooden dock and large windows"),
            ("living-room", "bright modern living room with minimalist furniture, a large sofa and tall windows"),
            ("scandinavian-bedroom", "calm Scandinavian bedroom with white linen, light wood and soft textures"),
            ("modern-kitchen", "modern kitchen interior with a marble island, wooden cabinets and pendant lights"),
            ("courtyard-house", "modern courtyard house with a green garden, stone paving and sliding glass doors"),
            ("cliffside-house", "modern cliffside house with cantilevered terraces above the sea"),
            ("desert-home", "modern desert home with warm earth tones, low walls and cacti in the garden"),
            ("rooftop-terrace", "rooftop terrace with lounge seating, planters and a city view"),
        ],
        "variants": [
            ("sunrise", "soft warm sunrise light"),
            ("golden-hour", "golden hour sunlight with long gentle shadows"),
            ("blue-hour", "blue hour twilight with warm glowing interior lights"),
            ("night", "night scene with softly glowing windows and subtle outdoor lighting"),
            ("bright-day", "bright clear daylight with a blue sky"),
            ("overcast", "soft overcast light with a calm, muted look"),
        ],
        "extras": ["clean architectural lines", "lush landscaping", "reflections in glass", "warm natural materials"],
        "suffix": "architectural photography, photorealistic, ultra detailed, sharp focus, 8k wallpaper",
    },
    # ------------------------------------------------------------- technology
    "technology": {
        "name": "Technology",
        "short": "Futuristic and abstract tech scenes, created by AI.",
        "long": (
            "Our technology wallpapers feature glowing circuits, neon city skylines, flowing data streams and abstract "
            "futuristic shapes. They are created with AI image tools and use deep, high-contrast colors that suit dark "
            "mode and OLED screens. Phone wallpapers use a tall 9:16 shape and desktop wallpapers use a wide 16:9 shape. "
            "None of the images use real brands or logos."
        ),
        "subjects": [
            ("futuristic-city", "futuristic city skyline with tall glass towers and glowing light trails on the roads"),
            ("circuit-board", "macro view of a glowing circuit board with fine traces and tiny lights"),
            ("data-flow", "abstract flowing streams of light and data particles moving through dark space"),
            ("neon-grid", "endless neon grid landscape stretching to a glowing horizon"),
            ("fiber-optic", "bundle of fiber optic cables with bright light running through them"),
            ("server-corridor", "long clean server room corridor with rows of racks and blue indicator lights"),
            ("glass-cube", "abstract glass cubes floating in a dark space, refracting colored light"),
            ("quantum-particles", "cloud of glowing particles forming a delicate abstract wave pattern"),
            ("digital-globe", "glowing digital globe made of connected points and thin lines of light"),
            ("robot-hand", "sleek metallic robotic hand reaching toward a glowing orb of light"),
            ("hologram-city", "translucent holographic city model glowing above a dark table"),
            ("light-tunnel", "tunnel of bright geometric light rings stretching into the distance"),
        ],
        "variants": [
            ("cyan-blue", "cyan and electric blue neon glow"),
            ("magenta-violet", "magenta and violet neon glow"),
            ("amber-orange", "amber and orange glow"),
            ("emerald-green", "emerald green glow"),
            ("silver-white", "clean silver and white light"),
            ("blue-gold", "deep blue with golden highlights"),
        ],
        "extras": ["clean minimal composition", "subtle depth of field", "soft light reflections", "fine glowing particles"],
        "suffix": "ultra detailed, sharp focus, high contrast, 8k wallpaper, no text, no logos",
    },
}
