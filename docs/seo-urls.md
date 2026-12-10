# Titles and clean bilingual URLs

Local implementation, 2026-09-14. Not yet published.

| Route | Title |
| --- | --- |
| `/` | Архітектура та дизайн інтер’єру у Львові · PISKOR Architect |
| `/en/` | Architecture & Interior Design in Lviv · PISKOR Architect |
| `/portfolio/` | Портфоліо архітектури та дизайну інтер’єру · PISKOR Architect |
| `/en/portfolio/` | Architecture & Interior Design Portfolio · PISKOR Architect |
| `/portfolio/2025/lviv-apartment/` | Дизайн квартири у Львові, 98 м² · PISKOR Architect |
| `/en/portfolio/2025/lviv-apartment/` | Apartment Interior Design in Lviv, 98 m² · PISKOR Architect |
| `/portfolio/2026/briukhovychi-house/` | Будинок у Брюховичах · PISKOR Architect |
| `/en/portfolio/2026/briukhovychi-house/` | House in Briukhovychi · PISKOR Architect |
| `/portfolio/2023/troyanda/` | Маркет «Троянда» · PISKOR Architect |
| `/en/portfolio/2023/troyanda/` | Troyanda flower market · PISKOR Architect |
| `/portfolio/2023/private-house-briukhovychi/` | Будинок у Брюховичах, 151 м² · PISKOR Architect |
| `/en/portfolio/2023/private-house-briukhovychi/` | House in Briukhovychi, 151 m² · PISKOR Architect |
| `/portfolio/2023/` | Проєкти 2023 року · PISKOR Architect |
| `/en/portfolio/2023/` | Projects from 2023 · PISKOR Architect |
| `/portfolio/2025/` | Проєкти 2025 року · PISKOR Architect |
| `/en/portfolio/2025/` | Projects from 2025 · PISKOR Architect |
| `/portfolio/2026/` | Проєкти 2026 року · PISKOR Architect |
| `/en/portfolio/2026/` | Projects from 2026 · PISKOR Architect |

Actual title tags use a vertical bar before the brand. Titles describe the service, location and project rather than the design-concept status. The project title rounds 97.72 m² to 98 m²; the exact area remains in the content.

Homepage metadata lives in `concept/_data/home_seo.yml`. Project metadata is in front matter. The shared SEO include emits unique titles, descriptions, self-canonicals, reciprocal uk/en/x-default alternates and Open Graph/Twitter metadata. The language switch keeps metadata and the clean language URL synchronized. `/en/` now has its own generated HTML and English metadata without requiring JavaScript.

## Section links

- Homepage: `#design-process`, `#architecture-services`, `#portfolio`, `#our-approach`, `#contact`.
- Project, both languages: `#project-story`, `#client-brief`, `#space-planning`, `#custom-storage`, `#materials-and-lighting`, `#design-result`, `#contact`.
- Semantic anchors deliberately remain stable between languages. They identify sections, not separately indexable pages. Old fragment names are recognized on the new pages.
- Per the user's explicit request, old `/lviv-apartment.html` and `/lviv-apartment-en.html` addresses are removed, with no redirect. Previously shared links to those addresses will return 404 after publication.
- Jekyll still writes directory index.html files. Public navigation and canonical URLs use trailing-slash routes, not .html links. GitHub Pages can still serve explicit /index.html requests; this is not a separate recommended URL.

## Verification and limits

Build validation now checks nested routes and root-relative resources. `scripts/check-seo.py` runs with every build and verifies all eighteen metadata/language pairs, canonical URLs, clean links and absence of the old project files. Browser checks verify all project links in both catalogs, year archives, titles, images, language switch plus reload, semantic/legacy fragments, portfolio navigation, lightbox and old-route 404s. All 26 gesture tests pass with updated section selectors.

Canonical pages in the production site are configured for indexing. Titles and slugs do not guarantee rankings. Main homepage content is still rendered by the existing JavaScript runtime; pre-rendering that content is a separate enhancement, not part of this URL/title edit. No content or visual redesign is intended.

## Generated search resources

`concept/sitemap.xml` and `concept/robots.txt` are native Jekyll templates. No new gems are needed. The shared SEO include also generates JSON-LD Organization and WebSite entities, plus CreativeWork and BreadcrumbList for project pages, using only existing public business facts.

`indexing_enabled: true` in `_config.yml` is the current policy. Canonical public HTML emits exactly one `index,follow,max-image-preview:large` tag. The not-found page emits `noindex,nofollow`; the retired 2026 bedroom aliases are no longer generated. `robots.txt` allows crawling so search engines can read these page-level directives and advertises the sitemap; it is not an access-control or model-training policy. Search services that ignore directives cannot be controlled by metadata alone.

Jekyll includes canonical pages with uk_url/en_url front matter and their language alternates. The sitemap excludes the not-found page and aliases with `redirect_to` or `sitemap: false`. It contains canonical human-facing pages.

The build takes `lastmod` from the Git timestamp of the latest significant change to each canonical page. It compares rendered main content, search metadata and authored media against `scripts/sitemap-lastmod-baseline.json` and subsequent first-parent commits. A change in a shared template or asset updates the affected pages. A deployment, asset delivery optimization or rebuild with identical content preserves the previous timestamp. The timestamps and source commits are available in `output/sitemap-lastmod/dates.json`. Local previews leave the date blank for uncommitted page changes. The Pages workflow checks the complete committed history and requires a date for every published URL.

The production build verifies index directives, crawl access, canonical URLs, sitemap membership and reciprocal language alternates for every generated page. After deployment, submit `https://piskor.com.ua/sitemap.xml` in the verified Google Search Console property and confirm that Search Console can fetch and parse it. Sitemap submission helps Google discover canonical URLs but does not guarantee that they will be indexed or ranked.

There is no universally required AI-only SEO file. llms.txt is not a substitute for crawlable HTML, canonical URLs and structured metadata. Training-crawler permissions remain separate from search indexing; Content Signals stay `ai-input=yes, ai-train=no, search=yes`.

Additional sources:

- https://developers.google.com/search/docs/crawling-indexing/block-indexing
- https://developers.google.com/search/docs/fundamentals/ai-optimization-guide

Sources checked for this work:

Catalog extension: projects now live in `concept/_projects/`. Both language catalogs render automatically from the collection using the shared `portfolio-projects.html` sorter. Numeric project_year sorts newest first; unknown years sort last and are not invented. The same list feeds CollectionPage/ItemList JSON-LD. Project breadcrumbs now include the real portfolio catalog, and homepage features link to the full catalog. Jekyll sitemap generation combines pages with collection documents.

- https://developers.google.com/search/docs/appearance/title-link
- https://developers.google.com/search/docs/crawling-indexing/url-structure
- https://developers.google.com/search/docs/crawling-indexing/links-crawlable
