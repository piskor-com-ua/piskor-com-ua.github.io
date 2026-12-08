# Публічний read-only HTTP MCP PISKOR

## Узгоджений контракт реалізації

Авторизовано замовником 19.10.2026. Один PR від main `1f9df5cf936059c95291fba1f2c888e2a806eb74`; активація Cloudflare тільки після мерджу, успішного Pages і перевірки відповідного CI artifact.

- Endpoint: `POST https://piskor.com.ua/mcp`, без query, anonymous public read-only. GET/HEAD/DELETE не відкривають stream/session і повертають 405; жодних write, повідомлень, приватних файлів, OAuth або облікових записів. OPTIONS лише коректний same-origin preflight.
- Версії: актуальна `2026-07-28` (server/discover, per-request _meta і відповідні metadata headers, resultType) та сумісність `2025-11-25` через initialize/initialized, JSON-only stateless transport. Не заявляти підтримку інших версій. Невідомі методи/версії та malformed requests повертають protocol/HTTP errors згідно версії.
- Три інструменти з `agent-resources/mcp-contract.json`: search_projects, get_project_details, get_contact_options. Параметри та пошукова семантика з browser WebMCP, включно з section texts; default language uk, explicit en. Жодної залежності від Accept-Language.
- Дані цих трьох інструментів походять із фінального artifact: project-catalog.json і публічні contact links головної. Під час запиту немає fetch до чужих URL, source files, origin catalog, credentials, KV/R2 або фонового оновлення. Дані й server version/revision відтворювані в matching Worker bundle; source fingerprint включено в manifest.
- Runtime handler `handleMcp(request, data)` у cloudflare/mcp-server.mjs повертає Response для /mcp, його query negatives і точних runtime-discovery URL; null для всього іншого. Викликається перед Markdown negotiation в існуючому Worker. HTML і asset passthrough залишаються такими самими.
- Discovery generation: scripts/mcp_discovery.py, `generate_mcp_data(site, revision)`, повертає `{contract, projects, contacts, publications}`. publications mapping exact path → `{body, contentType}`. Server Card тільки `/.well-known/mcp/server-card.json`, MCP guide `/agent-api/mcp.md`, runtime overlay RFC9727 `/.well-known/api-catalog` із збереженням нинішніх catalog entries. Runtime serving забезпечує атомарну активацію discovery із самим сервером; ці нові publications не копіюються до Pages.
- Server Card описує готовий Streamable HTTP endpoint, identity та protocol versions за актуальною upstream-схемою. Чинна Final extension не допускає tools/capabilities у картці: їх публікують реальні tools/list і guide. MIME картки application/mcp-server-card+json; public metadata CORS * тільки для картки, без credentials. Власні runtime discovery resources GET/HEAD, правильний MIME, no-store, Content-Signal і X-Piskor-MCP-Version=full git SHA. Не застосовувати robots headers, що суперечать погодженій відкритій індексації сайту.
- /mcp: обмеження body 16 KiB і читання stream з лімітом, bounded parameters/results і no-store. Публічний клієнт працює без сесій і облікових даних. Для відмови або збою ліміту без query application log містить лише фіксовані назви події, ліміту й результату; для запитів із query custom log не створюється. Cloudflare може додавати власні метадані; захист query у них потребує фактичної перевірки після релізу. Invalid present Origin →403, absent Origin дозволено для native clients, URL origin повинен бути production. Не додавати wildcard credentialed CORS. Fail-open на рівні CF захищає HTML, але quota exhaustion не є успішним MCP: перевіряти 404/5xx як failures.
- Вимога від 24.10.2026 дозволяє окрему місячну CDN-копію лише успішних публічних GET/HEAD discovery-документів за [політикою кешу](cloudflare-cache-policy.md). Їхній браузерний `no-store` та поточний version header зберігаються; MCP POST, preflight й помилки не використовують Cache API.

## Пошук по сайту через search_site

`search_site` з’являється у `tools/list` за наявності прив’язки `MCP_SITE_SEARCH`. Клієнт передає `query` і `language`. Worker відбирає документи за `og:locale` (`uk_UA` або `en_GB`) перед ранжуванням і повертає до трьох різних URL з уривками та оцінками. Видача обмежена опублікованими сторінками запитаної мови з локальної збірки. Порожній список означає відсутність збігів. Збій або тайм-аут індексу повертає помилку інструмента. Пошук має окремий ліміт `MCP_SITE_SEARCH_RATE_LIMITER` (30 викликів за хвилину на клієнта в межах Cloudflare location).

Для коротких українських запитів про інтер’єр квартири у Львові чи Відні та запитів про вартість або строки дизайну квартири Worker перевіряє до 40 фрагментів. Він враховує відмінки назв міст і може підняти один релевантний кейс або сторінку послуги за заголовком, описом та типом сторінки. Решта результатів зберігає порядок Cloudflare. Оцінка в результаті залишається оцінкою Cloudflare.

Зберіть Pages та локальний Worker, потім запустіть Wrangler на loopback. Конфігурація для розробки підключає один приватний індекс через віддалений binding.

```sh
python3 scripts/build-site.py
python3 scripts/build_markdown_worker.py --site _site --out output/search-site-dev --revision "$(git rev-parse HEAD)"
npx --yes --package=wrangler@4.172.0 wrangler dev --config cloudflare/wrangler.search-site-dev.jsonc
```

Локальний endpoint приймає MCP POST на `http://127.0.0.1:8787/mcp`. Вхід, вихід та помилки мають той самий формат, що й у чинного HTTP MCP. У production прив’язка `ai_search` з’єднує чинний Worker із тим самим приватним індексом. Публічний пошук доступний агентам через `/mcp`.

## Rate limiting та активація

Два вбудовані binding на кожну Cloudflare location: `MCP_EARLY_RATE_LIMITER` (`1782407602`, 120/60) для кожного POST `/mcp` до читання тіла, включно з помилковим query, Origin і JSON; `MCP_RATE_LIMITER` (`1782407601`, 120/60) для валідних викликів трьох базових інструментів. Ключ містить адресу з `CF-Connecting-IP`; за її відсутності або некоректного формату запити ділять окремий fallback. Не використовувати клієнтський X-Forwarded-For. IP — не автентифікація: NAT ділить бюджет, адреси можуть змінюватись. Ліміти приблизні, локальні для дата-центру й не захищають від розподіленої атаки та загальної квоти Workers. Перевищення →429 і Retry-After 60; збій або відсутність binding →503, обидві відповіді no-store. GET discovery, Markdown, HTML і assets не витрачають цих бюджетів.

Для додаткового захисту перед Worker підготовлено [WAF і план активації](cloudflare-mcp-abuse-protection.md). Конфігурація з цим PR ще не означає активного WAF. Безкоштовний Workers Logs налаштовано на 5% head sampling, invocation logs і traces вимкнено; дані додатка не містять запитів, заголовків чи IP. Журнали є вибіркою, а Cloudflare може збагачувати записи власними метаданими. До реального deployment перевірити поточні ціну/квоту та поведінку Free.

Binding застосовуються атомарно з matching Worker лише після погодженого мерджу та Pages; після активації перевірити обидва binding, версію й реальні calls. Denied/503 перевірені локально з test doubles; це не доказ production saturation. [Офіційний runtime API](https://developers.cloudflare.com/workers/runtime-apis/bindings/rate-limit/).

## Паралельна робота та приймання

Server owner: runtime, інтеграція у наявний Worker, deterministic matching bundle й його manifest. Discovery owner: generate_mcp_data, правдивий Server Card/schema provenance, MCP guide й runtime API catalog, власні Python-тести. QA owner: незалежні transport/protocol/data negative fixtures, реальний сумісний клієнт, parity UA/EN/section search, WebMCP single-registration і retry. Integration owner: P1 live release gate, CI, maintenance docs, artifact/publication verification.

Інтеграція послідовно після контракту: усі тести/build/schema → незалежний GPT-6.1 review → один PR/required CI → merge/Pages → matching Worker100% → protocol/client/API/discovery/HTTP/HTML/native WebMCP/is it agent ready → PSI10URL both modes. Зберігати невдалі speed measurements і коректні N/A; нинішній mobile LCP target не досягнутий, новий MCP сам по собі його не виправляє.

Primary specs: [MCP2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/streamable-http), [discovery](https://modelcontextprotocol.io/specification/2026-07-28/server/discover), [MCP2025-11-25](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports), [optional authorization](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization). Server Card proposal needs pinned provenance; its presence is not proof of working tools.

## Відкат і підтримка

Перед активацією зберегти поточний deployment/version ID і точну конфігурацію routes/privacy. При MCP-регресії повернути попередню перевірену версію Worker, зберігши Markdown і звичайний HTML; не вмикати старі експериментальні rewrite rules навмання. Повторити byte/language/version checks. Контент Worker повинен відповідати обраній публікації Pages. Відкат версії не слід вважати автоматичним видаленням runtime variables чи всіх binding/configuration settings: перечитати фактичний стан.
