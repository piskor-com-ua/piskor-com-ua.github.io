# Власна доставка Markdown через Worker

Це план власної реалізації, обраної замовником 19.10.2026 після невдалих bounded-тестів із PR #55. Він доповнює [базову конфігурацію](cloudflare-agent-delivery.md) й замінює припущення, що для подальшого дослідження достатньо лише Transform Rules. Стан застосування фіксується окремими післярелізними доказами; наявність цього документа не означає активного Worker або успішного isitagentready.

## Публічний HTTP MCP у тому самому Worker

На доручення замовника від 19.10.2026 цей самий bundle також містить [публічний read-only HTTP MCP](public-http-mcp.md). Точний `/mcp` і три runtime discovery resources обробляються перед Markdown negotiation; решта правил Markdown/HTML/assets залишаються такими самими. MCP-дані, Server Card і runtime API catalog вбудовуються з matching Pages artifact. Discovery активується атомарно з сервером, а не як окрема статична реклама у Pages.

Bindings `MCP_EARLY_RATE_LIMITER` і `MCP_RATE_LIMITER` з `cloudflare/wrangler.jsonc` обмежують відповідно всі MCP POST і окремо tools/call; збій повертає 503, перевищення 429. Plaintext `PUBLIC_EDGE_CACHE_ENABLED=true` окремо вмикає погоджений 24.10.2026 місячний кеш публічних документів за [політикою кешу](cloudflare-cache-policy.md). Немає KV/R2, нових секретів або платного upgrade. Після merge/Pages у versions upload передавати перевірений entrypoint, локально зібраний із matching Pages-артефакту, і повну конфігурацію; не запускати triggers deploy. Перед activation перевірити bundle/configuration hashes і точні binding values, після — версію, реальні виклики та cache hit/purge. Саме `--keep-vars` не замінює конфігурацію.

## Зміст і контракт

`scripts/build_markdown_worker.py` збирає окремий `output/markdown-worker/worker.mjs` з фінального Pages-артефакту. Він вбудовує вже згенеровані публічні Markdown та routing table; не читає приватні джерела, не конвертує HTML під час запиту, не потребує KV/R2, API-токена чи платного Markdown for Agents. Генератор Worker не переписує переданий Pages-артефакт; окремий профіль HTML-доставки описано нижче.

Відомий маршрут, GET/HEAD і точне значення Accept `text/markdown` отримують HTTP 200 зі справжніми байтами відповідного Markdown. Прямі відомі Markdown URL також працюють. HEAD має порожнє тіло. Markdown містить `Content-Type: text/markdown; charset=utf-8`, `Vary: Accept`, браузерний `Cache-Control: no-store`, чинні чотири discovery Link, `Content-Signal: ai-input=yes, ai-train=no, search=yes` і поточну версію bundle в `X-Piskor-Markdown-Version`. Публічні байти окремо кешуються через Cache API на 2678400 с: шлях документа й SHA-256 ізолюють копії, а version headers перебудовуються після перевіреного HIT. Публічні GET/HEAD MCP-документи використовують той самий механізм; MCP POST завжди no-store без cache lookup. Worker не додає глобальну заборону індексації.

Це обмежена negotiation, а не повний HTTP Accept parser. Runtime Headers об'єднує повторні Accept; рядок із комою не проходить. Не стверджувати збереження raw cardinality/whitespace: перевірити реальні H1/H2 негативні випадки. Wildcard, mixed media ranges, будь-який q, відсутній Accept, невідомий маршрут, неканонічний path, неузгоджений query й інші методи передаються через `fetch(request)` без заміни HTML. Невідомий шлях має зберегти origin 404. Для `/404.html` дозволені лише чинні точні мовні стани. Сумісність із параметрами канонічних URL визначає опублікований sitemap.

Усі канонічні сторінки з опублікованого `sitemap.xml` підтримують GET/HEAD із точним Accept `text/markdown` й параметрами URL за відсутності декодованого параметра `lang`. Відповідь містить канонічний Markdown тієї самої мови, а кеш документа використовує його шлях і хеш вмісту. HTML-запити передаються до origin із повним URL. `lang`, зокрема закодований або повторений, зберігає чинну поведінку мовного переходу та сторінки 404. Параметри запиту не відображаються у відповіді й не журналюються. Сторінки поза sitemap, прямі Markdown-адреси та службові маршрути зберігають чинний контракт. Якщо канонічна сторінка отримує параметр, що змінює її зміст, потрібно перевірити його поведінку в HTML і Markdown.

За відсутності `lang` на `/` мовний fallback — український (`Content-Language: uk`), незалежно від `Accept-Language` або мови браузера. `/en/` є явним вибором англійської версії, а не fallback, і зберігає англійський Markdown. Не визначати мову з несемантичних query-параметрів.

Підстава для корекції — обмежена production-діагностика 19.10.2026 о 08:51:29 UTC: runtime Worker побачив root GET, `query-present=yes`, `accept-class=exact`, `accept-length=13`; версія `61169c468aeedde0fc9283e231c88f770f9655b5`, Ray `a4ce8a887d935a71-VIE`. Значення або назва query не збирались. Це підтверджує відхилення через попередню вимогу порожнього query, але не доводить scanner PASS після корекції. Звичайний HTML-контроль у тому самому вікні зберіг байти Pages; діагностику прибрано перед подальшими перевірками.

`x-markdown-tokens` не вигадується: число токенів залежить від tokenizer і не є критерієм MIME. Cloudflare також [прибрав цей заголовок зі свого конвертера 09.10.2026](https://developers.cloudflare.com/changelog/post/2026-10-09-markdown-for-agents-in-process-conversion/).

## Окреме стиснене HTML-представлення Zabava EN

Експериментальна гілка для точного `/en/portfolio/2022/zabava-restaurant-sambir/` без query містить попередньо стиснені Brotli-байти **того самого фінального HTML Pages**. У production вона **вимкнена через `HTML_PRECOMPRESSED_DISABLED=true`**: після PR #59 живі проби показали, що Cloudflare нормалізує також `request.cf.clientAcceptEncoding` і параметризований `br;q=0` може потрапляти до цієї гілки. Node unit-тести не доводять збереження початкового заголовка на платформі. HTML проходить через origin; точний Markdown negotiation та MCP зберігають пріоритет. Не активувати гілку, спираючись лише на unit-тести або припущення про заголовки.

Експериментальний URL rewrite також вимкнений: Trace показував match, але live-перевірка не підтвердила потрібного вибору гілки. Окремі контрольні запити з вимкненою гілкою встановили наявну поведінку origin/Cloudflare — відповідь `br` для `br;q=0,gzip`; це обмеження не оголошується виправленим. Наступна оптимізація має вимірювати звичайну доставку origin і не залежати від цього експерименту.

Generator стискає фінальні байти з quality11 й записує HTML/source та compressed SHA-256, довжини, source path і revision до manifest. Worker передає готові байти через `encodeBody: 'manual'`, `Content-Encoding: br`, `Cache-Control: public, max-age=600, no-transform` та `Vary: Accept, Accept-Encoding`. Він зберігає discovery, content signals і CORS; representation-specific ETag підтримує GET/HEAD/304. `HTML_PRECOMPRESSED_DISABLED=true` вимикає лише цю гілку; Markdown/MCP і origin HTML залишаються доступними. Не змінювати довгий HTML TTL чи глобальне стиснення заради одного URL.

Для всіх профілів із `cloudflare/markosoli-html-delivery.json` перемикачі `enableVar` зберігаються в одній текстовій змінній `SCOPED_HTML_ENABLED`. Значення — точні імена ввімкнених перемикачів через кому без пробілів. Порожній рядок за замовчуванням вимикає всі профілі. Під час першого переходу перенести лише попередні значення `true` і додати погоджений перемикач. Надалі зберігати решту списку без змін. Перед активацією звірити набір імен у завантаженій версії й перевірити адреси з перевизначенням версії на 0% трафіку. Для відкату одного профілю вилучити лише його ім’я та повторити перевірки. Окремі змінні з іменами `enableVar` більше не створювати.

Конфігурація Wrangler задає безпечний default `HTML_PRECOMPRESSED_DISABLED: "true"`. Під час versions upload явно передавати `--var HTML_PRECOMPRESSED_DISABLED:true --var PUBLIC_EDGE_CACHE_ENABLED:true` і перевіряти обидва plaintext binding саме завантаженої версії до її активації разом із обома MCP rate-limit bindings. `--keep-vars`, попередній стан dashboard або успішний upload самі по собі не доводять значення binding нового чи named-environment deployment. Загальний Workers Caching перед Worker залишати вимкненим: керований кеш публічних документів працює всередині перевіреного handler.

Парність перевіряється при складанні та активації, **не порівнянням з origin під час кожного запиту**. Тому під час кожного наступного релізу обов’язково оновлювати Worker із matching artifact того самого main run та звіряти `X-Piskor-HTML-Version`, `X-Piskor-HTML-SHA256`, декодовані HTML-байти й ETag після публікації. Якщо таку парність неможливо забезпечити, до публікації нових Pages вимкнути селективну HTML-гілку через kill switch; не залишати старий bundle джерелом нового HTML. Успіх Pages окремо не завершує реліз.

Після активації перевірити реальну передачу `br` без повторного стиснення/ін’єкції, gzip-only/identity/`br;q=0`, HEAD/304, канонічну сторінку з query, UA-сторінку, 404, Markdown та всі три MCP tools. Unit-тест Node не емулює Cloudflare encoding/transforms. При розбіжності байтів або версії застосувати kill switch і origin fallback, зафіксувати відхилення та не оголошувати вимірювання прийнятими.

## Стиснене HTML-представлення Markosoli Vault Store UA

Для проєктів 2023 року [список Brotli 11](../cloudflare/markosoli-html-delivery.json) охоплює вісім українських сторінок (усі, крім `private-house-briukhovychi`) та дві англійські (`avalon-holiday-apartment` і `troyanda`). Для кожної звіряти розпакований документ з HTML Pages, межу `maxBytes`, окремий ключ і відповіді без Brotli. Нові перемикачі за замовчуванням вимкнено. Після мерджу синхронізувати точні шляхи в чинному правилі запиту та перевірити версію Worker без трафіку перед увімкненням.

Додаткові HTML у Base64 збільшують вихідний файл Worker. Для цього релізу локальна збірка обмежує його розмір до 3584 КіБ і додатково перевіряє обсяг після gzip до 1536 КіБ. В обох випадках перевищення зупиняє збірку до запису артефакту.

Для `/portfolio/2024/markosoli-vault-store/` збірка готує Brotli 11 з точного HTML Pages. Сторінка вбудовує мобільний AVIF із перевіреного оригіналу, зберігає адаптивні джерела поза перевіреним профілем і віддає оригінальні фото та Markdown. `MARKOSOLI_HTML_PRECOMPRESSED_ENABLED` за замовчуванням вимкнений. [Одне правило запиту](../cloudflare/markosoli-html-delivery.json) перезаписує службовий заголовок для кожного запиту в точній області дії. Воно передає ознаку обрізання заголовків і початковий `Accept-Encoding`. Worker потребує повного набору заголовків та підтвердження Brotli з обох джерел.

Після погодженого мерджу перевірити matching Pages. Валідувати конфігурацію через `dry_run=true` або в редакторі Cloudflare зі збереженням вимкнених чернеток. Перевірити точну область правил після застосування. Нову версію Worker з увімкненим Brotli спочатку додати до чинного deploy із часткою **0%**. Використати [override версії](https://developers.cloudflare.com/workers/versions-and-deployments/version-overrides/) і звірити ID у заголовку `X-Piskor-Worker-Version`.

Спільне [правило доставки HTML](../cloudflare/landing-html-delivery.json) прибирає `Speculation-Rules` також для цієї точної адреси. Worker зберігає `Vary: Accept, Accept-Encoding` і однаковий стиснений потік для звичайних і тестових запитів. На edge перевіряти обидва заголовки для HTML та умовного `304`.

- Перевірити відповідь для `br`, `gzip`, `br;q=0,gzip`, `identity`, порожнього або відсутнього заголовка, некоректної ваги, суперечливих значень у двох полях, клієнтського службового заголовка, запиту з `Range`, авторизацією, tracking-параметром і `Accept: text/markdown`.
- Звірити закодовані та декодовані байти, MIME, мову, `HEAD`, умовний `304` та ізоляцію кешів. Зіставити звичайні запити й контрольні маршрути з попередньою поведінкою. Лише після успішного edge-тесту спрямувати звичайний трафік на нову версію.
- Після активації виконати точкову інвалідацію за планом, включно з префіксом `/.well-known/piskor-cache/markosoli-vault-store-uk.br`. Перевірити TTL 31 день, нові байти, `MISS → HIT`, Markdown, нативні WebMCP-виклики й свіжі пари PSI.

## Відтворення й перевірки до публікації

```sh
npm ci --ignore-scripts
python3 scripts/build-site.py
python3 scripts/build_markdown_worker.py --site _site --out output/markdown-worker --revision "$(git rev-parse HEAD)"
node --test scripts/test-markdown-worker.mjs
git diff --check
```

Pre-commit локально виконує перевірки parity всіх Markdown/HEAD, негативних запитів і passthrough. Після Pages локально зібрати та перевірити окремий bundle з точного артефакту фактичного main deployment; окремий CI artifact Worker більше не створюється. `manifest.json` зв'язує revision, routes, Markdown і bundle з фактичними SHA-256. Не вкладати Worker у `_site`. `cloudflare/wrangler.jsonc` навмисно не має активних routes, workers.dev або preview URLs; observability обмежено налаштуваннями та подіями з [MCP security plan](cloudflare-mcp-abuse-protection.md). Немає автоматичної зміни Cloudflare чи нових secrets.

## Застосування після мерджу

- Дочекатися успішних PR CI, мерджу й Deploy Pages від актуального main. Завантажити саме `markdown-worker` **цього main run**, перевірити SHA bundle/manifest і всі Markdown проти фактичного Pages artifact. PR artifact не є доказом main deployment.
- Перед зміною зберегти поточні Worker routes, базові дев'ять правил, вимкнені experiments і cache settings. Перевірити свіжу account quota та добовий трафік. Workers Free має 100 000 запитів на день на акаунт; загальний route рахує також passthrough HTML. Не підключати paid plan чи платні bindings.
- Завантажити перевірений module як `piskor-markdown` без GitHub integration, workers.dev, preview URLs, Logs, Traces або bindings. Якщо UI спершу створює Hello World, до завантаження вмісту сайту вимкнути workers.dev/preview/logs; початковий placeholder не є реалізацією й не має route домену. Не вмикати стандартні invocation logs: вони можуть містити URL/headers. Створення Worker без route ще не активує його для сайту.
- Додати більш специфічний **no-script** route `https://piskor.com.ua/assets/*`, потім `https://piskor.com.ua/*` до Worker. Не змінювати DNS/origin/custom domain. Exact `/` не охоплює query; `/*` охоплює весь path, тому root-діагностику обмежує код, а не нібито строковий route.
- Для робочого route увімкнути та перечитати **Fail open при вичерпанні квоти**. `ctx.passThroughOnException()` покриває інший випадок і не замінює цей setting. Якщо UI не дозволяє гарантувати quota fail-open, не залишати production route активним. Зберегти route ID/попередній стан для негайного відкату.
- Початкові три URL rewrites можна залишити для контролю: Worker обробляє й відомий переписаний Markdown path. Після підтвердження Worker-версії та успішної повної матриці вимкнути лише ці три rewrites, щоб Worker став єдиним власником negotiation. Базові response headers, cache bypass та вимкнені redirects не розширювати. Перевірити знову без перекриття старими rewrites; за невдачі повернути саме попередній стан.
- Пройти реальні GET/HEAD, H1/H2, exact/negative Accept, query/мови, прямий Markdown, origin404 і HTML↔Markdown alternation. Звіряти байти з artifact; не приймати HTML з Markdown MIME. Перевірити кеші, HTML/CSS/JS/зображення, відсутність блокуючих robots headers на canonical HTML, consent, меню, UA/EN і три native WebMCP tools.

Для Worker acceptance запускати повну матрицю з `--expected-markdown-version MERGE_SHA`:

```sh
python3 scripts/check-agent-delivery.py --site ACTUAL_MAIN_PAGES_ARTIFACT --out NEW_EVIDENCE_DIRECTORY --expected-markdown-version MERGE_SHA
```

У кожній Markdown-відповіді потрібні один точний version header, `no-store` та відсутність спостереженого CF HIT. Згенерована Worker-відповідь може не мати `CF-Cache-Status`; його відсутність не підмінює перевірку source/route та чергування форматів. Старий режим verifier для rewrite-бази зберігає початкові cache checks. Виняток Cloudflare HTML injection дозволено додати лише через точний перевірений blob за звичайним контрактом verifier.

Це перевірка зовнішньої відповіді й актуальних метаданих, не твердження про відсутність внутрішньої CDN-копії. Після погодження від 24.10.2026 додатково запускати `scripts/check-public-cache.mjs` проти matching main Pages artifact: він перевіряє місячний TTL та справжній Cache API HIT публічних документів, усі стабільні публічні документи й репрезентативну версійовану статику. Зберігати control-plane proof edge TTL і окремий MISS→HIT після глобального prefix purge; не підміняти його локальним cache.delete або успішним put без наступного читання.

## Коротка діагностика сканера без журналів

За потреби встановити plaintext runtime variable `MD_DIAGNOSTIC_START` у майбутню UTC Unix-секунду. Код має жорстке вікно `[start, start + 180)` і працює тільки для GET до `/`, `/portfolio/` та `/en/portfolio/`. На головній маркер доступний у HTML 200. На двох каталогах він доступний також у negotiated Markdown 200. Query не відображається: лише ознака наявності. Accept не відображається: лише клас exact/html/missing/other та довжина. Немає IP, UA, cookies, authorization, raw URL/query, console logging, persist/tail/export або стороннього endpoint.

Content-Type зберігає справжню медіатипізацію з тимчасовими діагностичними параметрами. Маркер додається до відповіді клієнту після читання або запису CDN-копії. Тіло та заголовки кешованої копії не змінюються. Зберегти один звичайний контроль і один свіжий isolated Markdown scanner, їхні час/Ray/version. Для каталогів маркер у Markdown дає змогу підтвердити наявність query без запису його значень у журнали. Маркер показує лише runtime-поля Worker цього запиту, не початкові wire bytes. Відсутність маркера не доводить причину чи втрату Accept.

Прибрати variable після одного контрольованого вікна й перевірити звичайний Content-Type. Не залишати параметри під час фінального uninstrumented Content Site scan та PSI. Для зміни query/Accept policy потрібен конкретний фактичний доказ і review; жодних scanner/UA/IP винятків, підміни MIME чи вигаданих можливостей.

## Свіжість наступних публікацій

**Кожне оновлення контенту, HTML або Markdown потребує відповідного Worker bundle, локально зібраного з точного Pages-артефакту того самого main deployment.** Після Pages виконати перевірене завантаження нового Worker, потім звірити його `X-Piskor-Markdown-Version` та байти всіх Markdown із новим Pages artifact. До цього реліз не завершений. Не залишати старі факти в embedding і не називати наявність CI artifact автоматичним Cloudflare deploy.

Якщо синхронний paired rollout неможливий, спочатку вимкнути route і повернути перевірений baseline rewrite, який читає актуальний Markdown з Pages. Зберігати справжню причину fallback та повторно перевіряти delivery; попередній scanner PASS не переноситься на fallback автоматично.

Приймання Worker потребує свіжого Markdown PASS на isitagentready, повної HTTP-матриці, native WebMCP і Agentic 5/5. Зберігати також failures. Після остаточного Cloudflare стану повторити чинну вибірку 10 PSI URL обома режимами; це не замінює вимогу всіх сторінок та п'яти послідовних проходжень. Швидкісні вимоги залишаються відкритими до фактичного виконання.

## Відкат

При регресії вимкнути/прибрати тільки новий Worker route за збереженим ID, повернути три початкові rewrite expressions/status, прибрати diagnostic variable. No-script assets route сам не виконує код. Перечитати стан у UI й звірити HTML/MD/HEAD/404, кеші, policy, дизайн і agent tools. Не чіпати DNSSEC, origin, безпеку, аналітику, indexing або TTL сторонніх ресурсів.

Первинні джерела: [Routes і matching](https://developers.cloudflare.com/workers/configuration/routing/routes/), [limits і quota fail-open](https://developers.cloudflare.com/workers/platform/limits/), [passThroughOnException](https://developers.cloudflare.com/workers/runtime-apis/context/), [актуальний ліміт bundle](https://developers.cloudflare.com/changelog/post/2026-09-04-increased-worker-size-limit/), [Worker logs](https://developers.cloudflare.com/workers/observability/logs/workers-logs/).


## Запис першої копії HTML для Zabava EN

Лише для публічного GET `/en/portfolio/2022/zabava-restaurant-sambir/` із погодженим Brotli та порожнім Cache API повертати перевірений HTML із поточної збірки, передаючи запис копії в [`ctx.waitUntil`](https://developers.cloudflare.com/workers/examples/cache-api/). Зберігати окремий ключ із хешем, 31-денний TTL та перевалідацію браузером. Відповідь `MISS` означає, що на момент читання копії не було. Успіх запису підтверджувати наступним `HIT` із перевіркою версії, MIME та байтів. Паралельний запит до завершення запису може дати ще один `MISS`.

За відсутності `waitUntil` або під час відновлення пошкодженої копії очікувати завершення запису. Зберігати чинні винятки для приватних запитів, умовні відповіді, обробку Markdown і решту маршрутів. Перевіряти недоступність сховища, повторний запит і помилки відкладеного запису тестами Worker.
