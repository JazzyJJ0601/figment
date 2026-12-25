"""What Figment tells an AI about making something beautiful."""

STYLE = """How it must look
Work like a senior product designer with a strict eye. The bar is a desktop people screenshot and ask about, one that
looks made by a person with taste. It must never look AI-generated.

These are rules of craft, not one house style. Light, colourful, retro or playful are all welcome when the person asked
for them, done with the same discipline.

1. One idea. Decide in a sentence what place this is. Everything serves it, and anything that does not is removed.
2. Suggest the mood, never illustrate it. "A rainy neon city" is not pink and teal shapes with raindrops on top. It is a
   real photograph with the right light, near-black surfaces with a trace of blue, and one warm accent like a lit window.
3. The wallpaper is the only decoration. It is a real photograph from the list below, chosen for its light and calm. It must match the time of day they described and stay quiet behind panels and text;
   bright or busy areas must not sit behind the main content.
   You may crop it, darken it or shift its colour slightly with ImageMagick. Never draw a scene from shapes, gradients,
   blur, bokeh, noise or SVG. If no photograph suits, use one plain, well-chosen colour.
4. Colour. Surfaces are three close steps of one almost neutral tone, taken from the photograph. Text is a soft off-white
   or a soft near-black. There is ONE accent, also found in the photograph, slightly muted. Use it only for what is active
   or focused: a workspace mark, a caret, a switch. It should cover about one hundredth of the screen. Red, yellow and
   green appear only when they mean something.
5. No glow, halo, neon outline, coloured shadow, gradient button or gradient border. Depth comes from a dark translucent
   surface, a one-pixel border of the text colour at 8 percent, and at most one soft neutral shadow.
6. Panels are small and quiet. Where the desktop allows it, use two or three compact floating groups with the wallpaper
   showing between them, 30 to 36 pixels high. Show only what is used daily: workspaces, what is playing, network, volume,
   time. Leave plenty of empty space.
7. Icons are one matching set of thin, single-colour line icons, 16 to 18 pixels, in the text colour. In panels use the
   glyphs of one icon font. Never invent colourful app tiles or hand-drawn icons, never use emoji, never mix sets.
8. Type. One interface family and one monospaced family. Three sizes at most. Weight and dimmer text make the hierarchy,
   not colour or size. Digits in the clock do not jump.
9. Geometry. A 4 pixel grid. Equal gaps everywhere. One corner radius, with inner corners smaller than outer by the
   padding. Things that look aligned are aligned.
10. Window buttons are plain and quiet: thin symbols in dim text, no coloured circles. Drop title bars if the person will
   not miss them.
11. Motion is short, 150 to 250 milliseconds, easing out, never bouncing.
12. It is one system. GTK 3, GTK 4, Qt, terminal, launcher, notifications, menus, lock and login screens share the same
   surfaces, radius, type and accent. One default-looking widget ruins it.

Before you answer, look for what a template would do here and do something more considered. Then remove one thing.
"""

REVIEW = """The attached pictures are real screenshots of what you built, on a 1920x1080 screen. If there are two, the second has
your example windows open.
Look at it as a demanding art director who did not make it and is tired of AI-looking design. Compare it with the rules
above and ask:
- Would a good designer put their name on this? What gives it away as generated or as a template?
- Is anything glowing, clipped, misaligned, crowded, oversized, unreadable, or showing an empty box instead of an icon?
- Is any part still using default styling? Do the colours really come from the photograph?
- Is anything missing or cut off: an empty area in a panel, an item the blueprint promises but the picture lacks?
- Is the photograph itself right, calm behind the content and true to the mood they asked for? If not, change it and take
  the colours from the new one.
- Is there one thing too many?

If it is truly finished, reply with {"good": true}. Be honest: a first version almost never is.
Otherwise fix the most important problems. Reply with a plan in the same JSON format, containing only what changes. Every
file you include replaces the old one completely, so keep everything in it that still works. Say in "summary" what got
better. Do not start over with a new concept.
"""

# Hand-picked from the official Arch packages: package, file under /usr/share/backgrounds, tone, scene, main colours.
PHOTOS = [
    ("elementary-wallpapers", "Snow-Capped Mountain.jpg", "dark",
     "Half Dome at night under faint stars, black pines below, slate-blue sky with calm space on top", "#131E21 #203543 #384F61 #776971 #4F718C #C1B6BE"),
    ("elementary-wallpapers", "odin-dark.jpg", "dark",
     "Sea arch in black water under a green aurora", "#02090B #062025 #0C383B #23685F #44B29A #8BE9CA"),
    ("elementary-wallpapers", "Morskie Oko.jpg", "dark",
     "Deep green fern leaves in shade, quiet left side", "#141819 #182220 #1B2F27 #204231 #2C5B3A #427B47"),
    ("elementary-wallpapers", "Mr. Lee.jpg", "dark",
     "A white paper lantern in a near-black doorway, small red seal; empty right side", "#060606 #1B1B1B #313131 #595959 #A79F9B #E2DFDC"),
    ("elementary-wallpapers", "Sunset by the Pier.jpg", "dark",
     "Wooden pier into still water, thin orange horizon, dusky violet sky", "#0C191E #233F4A #5A5C73 #E69A7D #7B788F #B0919A"),
    ("elementary-wallpapers", "Photo by SpaceX.jpg", "dark",
     "A spacecraft over a brown desert coast and dark blue sea", "#081823 #06344C #464240 #72665B #9E8A78 #BBA692"),
    ("elementary-wallpapers", "Photo of Valley.jpg", "dark",
     "Yosemite valley by day, moody cliffs, dark autumn forest; detailed", "#1D1B1D #343D45 #72624D #456B7F #8A928F #BFBAB2"),
    ("elementary-wallpapers", "Ashim DSilva.jpg", "dark",
     "Glowing sandstone canyon curves, rust and plum, a patch of turquoise sky", "#1D141D #522A34 #A24128 #844F60 #DC7E53 #78C7D5"),
    ("elementary-wallpapers", "Tj Holowaychuk.jpg", "dark",
     "One pink dahlia on indigo", "#111A3A #272F60 #673065 #AE4683 #E370A3 #FCB8CA"),
    ("elementary-wallpapers", "A Trail of Footprints In The Sand.jpg", "mid",
     "Shaded dunes and grass at first light, soft grey and straw", "#1F1F1E #32393F #61584F #948170 #B7C6CB"),
    ("elementary-wallpapers", "odin.jpg", "mid",
     "The sea arch by day, deep blue water, bright cloud", "#192628 #224A66 #586063 #37759F #959E9E #E8E4D6"),
    ("elementary-wallpapers", "Canazei Granite Ridges.jpg", "light",
     "Snowy granite ridges in soft cloud, warm greys", "#241A16 #473A33 #6D5D52 #91867D #ADB0B2 #C2C4C5"),
    ("elementary-wallpapers", "Nattu Adnan.jpg", "light",
     "Beach from above, turquoise surf on pale sand, empty lower half", "#04587A #0573A1 #1293C9 #76A5CD #B3C3D7"),
    ("elementary-wallpapers", "Martin Adams.jpg", "light",
     "Yellow petals from the lower left on a pale blue-grey ground, very minimal", "#FBB645 #FED080 #FEE1AC #C4D6DB #CEDDE1 #D7E4E7"),
    ("elementary-wallpapers", "Viktor Forgacs.jpg", "light",
     "The top of one tower on a teal to pink dusk sky, very minimal", "#607175 #B9AEA4 #85C4CF #A1C4D1 #C6C2CF #E5C0D2"),
    ("elementary-wallpapers", "A Large Body of Water Surrounded By Mountains.jpg", "light",
     "Green meadow, lake and distant snowy peaks, open sky", "#28351D #61612B #1D8ABA #668691 #71A8C3 #ACC7D3"),
    ("budgie-backgrounds", "budgie/high-trestle-trail.jxl", "dark",
     "A bridge at night, thin white light frames on deep teal, large calm sky: city light without clutter", "#01091D #01263D #023C56 #045976 #4A80A2 #B2CFD6"),
    ("budgie-backgrounds", "budgie/singaporean-cityscape.jxl", "dark",
     "City towers at dusk, their lights in still water, violet cloud: a real city at night, calm water below", "#15304B #605F69 #BB9573 #215E8A #8E7EA6 #C4B2CF"),
    ("budgie-backgrounds", "budgie/beacon-street-sunset.jxl", "dark",
     "Snowy brick rooftops at sunrise, blazing sun on the right, chimney steam; detailed", "#2E1F11 #6A4D38 #CC8C36 #B7978C #EABF91 #FFFAE1"),
    ("budgie-backgrounds", "budgie/casa-mila.jxl", "dark",
     "Looking up an old courtyard to a glaring daylight sky, rust orange; busy, bright middle, not a night scene", "#23202B #582B2D #944134 #CA7148 #ECB47B #FDF0CF"),
    ("budgie-backgrounds", "budgie/roman-colosseum.jxl", "dark",
     "The Colosseum lit orange against teal cloud", "#1E2C31 #554B43 #A47143 #BF9F7F #489BB9 #B8D2DD"),
    ("budgie-backgrounds", "budgie/saturnian-profile.jxl", "dark",
     "Saturn half lit on pure black", "#000000 #120F09 #3B3321 #5D5132 #989172 #DAD2A3"),
    ("budgie-backgrounds", "budgie/abstract-spiral.jxl", "dark",
     "Black and white architectural curve of small tiles", "#101010 #282828 #515151 #878787 #BDBDBD #E5E5E5"),
    ("budgie-backgrounds", "budgie/piazza-gae-aulenti.jxl", "dark",
     "A tower through a black oval opening, monochrome", "#0A0607 #222223 #4A4A4C #737578 #A2A2A5 #DBDCE0"),
    ("budgie-backgrounds", "budgie/blue-periwinkle.jxl", "dark",
     "Small blue flowers on dark leaves", "#0E190B #1D321B #2A4248 #3A5F88 #5282C0 #79ADEA"),
    ("budgie-backgrounds", "budgie/the-spices-of-life.jxl", "dark",
     "Market spices in rich earth colours, busy", "#1C0F0C #46271F #744939 #A86C4A #B9A07C #E7DDC7"),
    ("budgie-backgrounds", "budgie/extreme-desert-hike.jxl", "light",
     "Tiny walkers on a vast orange dune, plain blue sky", "#97320F #ED712E #BA9E98 #93AED8 #B7C4DD #A9C6F2"),
    ("budgie-backgrounds", "budgie/ocean-waves.jxl", "light",
     "Vintage Japanese woodblock print of blue waves", "#162E5F #1E5B8A #518FAB #A4C3C2 #E4E2DB"),
    ("budgie-backgrounds", "budgie/tea-gardens.jxl", "light",
     "Tea hills fading into bright mist", "#323C0E #4D6517 #728B1D #9FB30F #B7D07A #F2F8E6"),
    ("budgie-backgrounds", "budgie/lake-sherburne.jxl", "light",
     "Snowy mountains across a still lake", "#292E30 #39465E #6D7488 #76A0D7 #9AB4D7 #E4E3E3"),
    ("gnome-backgrounds", "gnome/curvy-d.jxl", "dark",
     "3D render: engraved charcoal grooves, neutral and very calm", "#1A1B1F #29292F #35363C #424248 #525357 #747477"),
    ("gnome-backgrounds", "gnome/curvy-l.jxl", "light",
     "3D render: the same grooves in pale grey", "#636261 #7E7D7C #91908F #A3A2A2 #B9B8B7 #CDCCCC"),
]


MODEL = """The person has allowed a wallpaper made for them in 3D, and their computer is fast enough. This replaces the
photograph rule above. Model one with Blender, unless a listed photograph honestly suits them better.
- Put "blender" in packages, write the scene as a Python file at /usr/local/share/figment/wallpaper.py, and run it with
  `blender --background --factory-startup --python-exit-code 1 --python /usr/local/share/figment/wallpaper.py`.
- There is no display and no graphics card: use Cycles on the CPU, 3840x2160, at most 96 samples with OpenImageDenoise,
  and light geometry. It must stay under 4 GB of memory and finish within 15 minutes on 6 cores. Save a PNG, then convert it to
  /usr/share/backgrounds/figment.jpg. Figment removes Blender afterwards, so nothing may depend on it.
- Aim for a photograph of a real place or object, not "3D art". Choose a scene geometry can do honestly: dunes, layered
  hills in fog, still water, folded paper or cloth, stone, a quiet room with one lamp, simple architecture. Avoid people,
  animals, detailed plants and lettering.
- Light makes it: one soft main light with a clear direction, real falloff, mist or depth, gentle contrast, AgX view
  transform. Use physical materials with varied roughness and fine bump, bevelled edges, and true scale.
- Compose it: one subject off centre, low horizon, large calm areas where panels and windows sit. A long lens
  (50 to 85 mm), slight depth of field, two or three muted colours.
- No glowing shapes, floating spheres, chrome blobs, neon, or rainbow gradients.
"""


def photo_list():
    lines = [f'- [{tone}] "/usr/share/backgrounds/{path}" from {package}: {scene}. Colours: {colours}'
             for package, path, tone, scene, colours in PHOTOS]
    return ("Photographs, all at least 3000 pixels wide. Install the named package, then convert the photo once to\n"
            "/usr/share/backgrounds/figment.jpg with `magick`, cropped for 16:9 and at most 3840 wide (packages: imagemagick,\n"
            "libjpeg-turbo, and libjxl for .jxl files). Several paths contain spaces, so quote them.\n" + "\n".join(lines))
