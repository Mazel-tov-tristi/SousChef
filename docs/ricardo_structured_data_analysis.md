# Ricardo Structured Recipe Data Analysis

Retrieved: 2026-08-01

## Method

The 10 public English-language URLs in `data/pilots/ricardo_pilot_recipes.csv` were requested individually using ordinary unauthenticated HTTP GET requests with a descriptive research user agent and a one-second delay between requests. No authentication, access control, rate limit, or anti-automation mechanism was bypassed. Only HTML was retrieved; no recipe image was downloaded.

For each response, every `<script type="application/ld+json">` element was located, parsed as JSON, and recursively searched for an object whose `@type` was `Recipe` (or an array containing `Recipe`). Field availability below means that the field existed and had a nonempty value at retrieval time. This matters because Ricardo emitted an empty `keywords` property on two pages.

One representative Recipe object from RICARDO_0002 was saved as a sanitized parser fixture. Image URLs, reviews, tags, video data, website graph data, and other unrelated page content were removed. Its JSON-LD recipe, including the original nested `HowToSection`/`HowToStep` shape, was otherwise retained with source and retrieval metadata.

## Coverage and formats found

- Pages inspected: **10 of 10**.
- HTTP result: **10 HTTP 200 responses**.
- Structured format: **JSON-LD using Schema.org vocabulary**.
- JSON-LD blocks: **one parseable block on every page**.
- Recipe objects: **exactly one `Recipe` in every block/page**.
- Other recipe formats: no Microdata or RDFa inspection was needed because usable JSON-LD Recipe data was present on every page.

## Field availability by recipe

`Y` means present and nonempty; `-` means absent or empty. Ingredient (`Ing`) and instruction (`Inst`) entries show array element counts. `Cuisine` is `recipeCuisine`, `Rating` is `aggregateRating`, `Published` is `datePublished`, and `Modified` is `dateModified`.

| Recipe ID | Type | Name | Desc | Yield | Prep | Cook | Total | Ing | Inst | Category | Cuisine | Keywords | Nutrition | Rating | Image | Author | Published | Modified |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| RICARDO_0001 | Y | Y | Y | Y | Y | Y | Y | 13 | 1 | Y | - | - | - | Y | Y | Y | Y | - |
| RICARDO_0002 | Y | Y | Y | Y | Y | Y | Y | 11 | 1 | Y | - | Y | Y | Y | Y | Y | Y | - |
| RICARDO_0003 | Y | Y | Y | Y | Y | Y | Y | 15 | 2 | Y | - | Y | - | Y | Y | Y | Y | - |
| RICARDO_0004 | Y | Y | Y | Y | Y | Y | Y | 16 | 1 | Y | - | Y | - | - | Y | Y | Y | - |
| RICARDO_0005 | Y | Y | Y | Y | Y | Y | Y | 9 | 1 | Y | - | Y | Y | Y | Y | Y | Y | - |
| RICARDO_0006 | Y | Y | Y | Y | Y | Y | Y | 14 | 2 | Y | - | - | - | Y | Y | Y | Y | - |
| RICARDO_0007 | Y | Y | Y | Y | Y | Y | Y | 17 | 2 | Y | - | Y | - | Y | Y | Y | Y | - |
| RICARDO_0008 | Y | Y | Y | Y | Y | Y | Y | 13 | 2 | Y | - | Y | Y | Y | Y | Y | Y | - |
| RICARDO_0009 | Y | Y | Y | Y | Y | Y | Y | 11 | 3 | Y | - | Y | - | Y | Y | Y | Y | - |
| RICARDO_0010 | Y | Y | Y | Y | Y | Y | Y | 15 | 1 | Y | - | Y | Y | Y | Y | Y | Y | - |

## Fields available on every page

The following 13 requested fields were present and nonempty on all 10 pages:

`@type`, `name`, `description`, `recipeYield`, `prepTime`, `cookTime`, `totalTime`, `recipeIngredient`, `recipeInstructions`, `recipeCategory`, `image`, `author`, and `datePublished`.

Common shapes were stable: `@type` was the string `Recipe`; ingredients and instructions were arrays; images were arrays of three remote URL strings; author was a `Person` object; and durations were ISO 8601 strings.

## Fields available only on some pages

| Field | Availability | Recipes with usable values |
|---|---:|---|
| `keywords` | 8/10 | RICARDO_0002, RICARDO_0003, RICARDO_0004, RICARDO_0005, RICARDO_0007, RICARDO_0008, RICARDO_0009, RICARDO_0010 |
| `nutrition` | 4/10 | RICARDO_0002, RICARDO_0005, RICARDO_0008, RICARDO_0010 |
| `aggregateRating` | 9/10 | All except RICARDO_0004 |

`nutrition`, when present, was a `NutritionInformation` object containing only a calorie string in this sample. `aggregateRating`, when present, contained numeric `ratingValue` and `ratingCount` plus string `bestRating` and `worstRating` values.

## Missing or inconsistent fields

- `recipeCuisine` was absent on all 10 pages, even where the visible categorization or pilot notes imply Chinese, British, Italian, French, or other cuisine information.
- `dateModified` was absent on all 10 pages.
- `keywords` existed but was empty on RICARDO_0001 and RICARDO_0006; import logic must treat empty strings as missing.
- `aggregateRating` was absent on RICARDO_0004, so ratings cannot be required.
- The nonstandard `recipeSubCategories` field was present on every page and carries useful categories such as cuisine, diet, technique, and occasion, but mixes several concepts.
- The JSON-LD `totalTime` excludes non-active waiting/cooling time on some pages. For example, RICARDO_0003 reports `PT1H10M` rather than the pilot dataset's 1 h 40 min including waiting, and RICARDO_0009 reports `PT1H45M` rather than 5 h 45 min including cooling.

## Data quality observations

- Names, descriptions, yields, times, ingredient arrays, and instruction structures were machine-readable on every page.
- Six descriptions merely repeat the recipe name; only RICARDO_0006 and RICARDO_0008 have substantial descriptive copy, while the remaining descriptions offer little enrichment.
- Yields are display strings such as `4 serving(s)` or `6 serving(s)`, not numeric values. RICARDO_0001's visible page says 4 to 6 servings, but its JSON-LD says `6 serving(s)`.
- Ingredients remain free text with mixed customary and metric quantities. RICARDO_0002 includes the apparent source typo `15 m` instead of `15 ml`; structured data should not be assumed error-free.
- Instructions are nested as one to three `HowToSection` objects, each containing `HowToStep` objects. A section count is not a step count.
- `recipeCategory` is broad (`Main Dishes`, `Appetizers`, or `Desserts`). The nonstandard subcategory and tags fields are richer but need controlled interpretation.
- Rating and nutrition coverage is incomplete and therefore unsuitable as a hard importer requirement.
- Published timestamps include UTC offsets and are consistently strings.

## Parsing risks

1. JSON-LD may be a top-level object, array, or graph in future pages; locate Recipe nodes recursively instead of assuming a fixed root.
2. `@type` may legally be either a string or an array; support both.
3. Preserve instruction section boundaries while flattening steps only as a deliberate downstream choice.
4. Treat missing, null, empty-string, and empty-array optional fields equivalently.
5. Parse ISO 8601 durations, but do not infer waiting/cooling time from `totalTime`; it is not represented consistently with the visible page.
6. Keep yield text and any parsed numeric/range representation separately because the JSON-LD value can lose a visible range.
7. Do not map `recipeSubCategories` directly to cuisine: its values combine cuisine with ingredient, diet, occasion, and marketing classifications.
8. Remote image URLs are metadata, not permission or a requirement to download images.
9. Source typos and mixed units require later validation/normalization rather than silent correction during import.
10. Ratings and reviews are mutable page data; importer tests should not assert current counts or retain unnecessary user review content.

## Recommendation for the importer

For P0.4, implement a small JSON-LD extraction boundary that recursively selects exactly one Recipe object and validates only the consistently useful core: name, nonempty ingredient list, and source URL, with yield and ISO duration strings treated as optional-to-parse rather than assumed normalized. Model description, category, author, publication date, ratings, nutrition, keywords, and image URLs as optional metadata. Parse `HowToSection` and `HowToStep` structurally, but keep instruction persistence out of scope unless explicitly authorized. Record source URL and retrieval timestamp, retain raw source strings for traceability, and emit validation warnings for discrepancies instead of silently repairing data.

The production importer should not depend on `recipeCuisine`, `dateModified`, nutrition, ratings, or keywords. Cuisine classification should be a separate, evidence-based mapping step using reviewed subcategories rather than an assumed Schema.org field.
