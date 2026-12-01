# Аудит правил Cloudflare: план до погодження

Стан: **пропозиція, не застосовано**. Огляд Dashboard зони `piskor.com.ua` 01.12.2026, база репозиторію `934253be775cb925fd23ecca02df0b0a1afb2ce1`. Це знімок стану, а не декларативний повний експорт rulesets. Перед виконанням повторно звірити стан та зберегти повні визначення, порядок і версії. Інші правила, налаштування безпеки та індексації цим планом не змінюються.

## Рішення за правилами

У таблиці ID і стан відповідають Dashboard. «Залишити» означає зберегти стан, вираз, дію й порядок; «видалити» — лише запропонована дія після погодження, мерджу та перевірки релізу.

| Тип і назва | ID | Стан | Пропозиція та причина |
|---|---|---|---|
| Redirect: PISKOR bounded exact Markdown root redirect trial | `82cfe4118ae24b1abbd6d67ec3538275` | Вимкнено | Видалити: одноразовий 307-тест, вікно `[1792394724, 1792394904)` завершилося. |
| Rewrite: PISKOR exact Markdown request: public directory pages | `84a23e72b0aa4985b64bc6e04b0a60db` | Вимкнено | Залишити як документований резервний маршрут для Worker. |
| Rewrite: PISKOR exact Markdown request: explicit English 404 document | `8d3d100a8a0241e1824ee37ff947f146` | Вимкнено | Залишити разом із двома іншими правилами резерву. |
| Rewrite: PISKOR exact Markdown request: explicit 404 document URL | `9678f0c005084d65b6acd322dfe923d1` | Вимкнено | Залишити разом із двома іншими правилами резерву. |
| Rewrite: Zabava EN encoding parameters: origin fallback | `861461e3100a49c2bf02553ff93cd852` | Вимкнено | Залишити вимкненим: експеримент не підтвердив потрібної поведінки. |
| Rewrite: Isolate new public query cache entries | `fb36be8768ea43fcb0aa019af7489a69` | Активно | Залишити: ізоляція поточного простору ключів query-кешу. |
| Cache: Versioned static assets — month browser and edge | `91509ab48a714ae5879a3ae57108e728` | Активно | Залишити: версійована статика й місячний TTL. |
| Cache: Public resources — month edge, browser revalidation | `942b1ff9db244530aa0af5fd81c34ae1` | Активно | Залишити: публічний кеш і перевалідація браузера. |
| Cache: PISKOR agent Markdown: bypass edge cache | `43c0a00053924fde965e504847bcd87b` | Активно | Залишити: обхід звичайного edge-кешу origin Markdown; окрема керована копія Worker Cache API має власні ключі та інвалідацію. |
| Cache: PISKOR authorized requests — bypass cache | `72556e90d4ab404b91d52beca749cba5` | Активно | Залишити як додатковий захист поряд із WAF. |
| Cache Response: Tag public response variants by exact request path | `776aba5b441947958d74ffa93eea31c9` | Активно | Залишити: точковий purge query-варіантів через теги. |
| Response: piskor-agent-discovery-policy | `556a717b9d2042f7ba61153a9ec1fc45` | Активно | Залишити: discovery і content signals. |
| Response: piskor-agent-vary | `b37279b7ae6c4aaba21067c65d92b81f` | Активно | Залишити: заголовок для negotiation; сам по собі не ізолює CDN cache key. |
| Response: piskor-agent-markdown-type | `8bb48af932b440f7ad37cb8dbd6ca3bc` | Активно | Залишити: MIME Markdown. |
| Response: piskor-agent-ard-type | `241b3d0ec6784f35b7b7b58cbadd6275` | Активно | Залишити: MIME agent discovery. |
| Response: piskor-agent-api-catalog-type | `d2589138300449e499dd4006e31277df` | Активно | Залишити: MIME API catalog. |
| Response: PISKOR reversible font Early Hints experiment | `3608506f19774f75adfc02cac7a526dc` | Вимкнено | Не активувати: посилається на історичний `v=49e6d51c6186`; залишити до окремого рішення щодо експерименту й вимірювань сторінок. |
| Response: PISKOR bounded Markdown delivery diagnostic | `ec56d2a0eb8a4a9d922c04087806f8e3` | Вимкнено | Видалити: одноразова діагностика, вікно `[1792395383, 1792395563)` завершилося. |
| Response: PISKOR Zabava EN compact response headers | `e2247fe3cc354dc0afe452931df0405e` | Активно | Залишити: чинна специфічна оптимізація; видалення потребує окремої оцінки сторінки. |
| Response: Omit Speed Brain fetch on service landings | за назвою у Dashboard | Активно | Залишити: чинна оптимізація чотирьох службових сторінок. |
| Response: PISKOR prevent browser storage of WAF blocks | `5c426f068db74a55aebd345dfb0ce1d8` | Активно | Залишити: `Cache-Control: no-store` для WAF blocks. |
| Compression: Portfolio HTML — Brotli then Gzip | `56e5c15e948e4b1b87c3247e40f219ec` | Активно | Залишити; Dashboard показує дію `auto`. |
| Compression: Prefer Brotli for service landing HTML | `a83ea55ac91640b89e9a0f94f2c05352` | Активно | Залишити: чинна поведінка сервісних сторінок. |
| WAF Custom: PISKOR reject Authorization before origin | `69384bbf21bc491487ae69f613a257e2` | Активно | Залишити: блокування будь-якого заголовка Authorization до origin. |

Активувати додаткові вимкнені правила підстав не виявлено. Три вимкнені Markdown rewrites — резерв із [плану Worker](cloudflare-markdown-worker.md), а не правила, які можна безумовно ввімкнути паралельно. Старі обмежені діагностичні сценарії описані в [плані fallback](cloudflare-markdown-fallback.md); видалення конкретних прострочених записів не видаляє документацію або можливість підготувати нове вікно після окремого погодження.

Dashboard також показав: Configuration, Origin, Request Header Transform і Trace — без створених правил; Page Rules — 0; account Bulk Redirect Lists — 0; WAF rate limiting — 0, окремих створених Managed rules немає, Cloudflare default response protection застосовується. У Managed Transforms усі сім показаних перемикачів вимкнені. Snippets показує сторінку upgrade, Cloud Connector — вибір провайдера; ці екрани не є повним API-експортом усіх можливих account-level політик. Інших дій щодо них не пропонується.

Worker Routes: `https://piskor.com.ua/*` спрямовує на `piskor-markdown`, а специфічніший `https://piskor.com.ua/assets/*` не має скрипту і виключає статику з Worker. Обидва зберегти: [Cloudflare описує дію маршруту без Worker](https://developers.cloudflare.com/workers/configuration/routing/routes/). Нульова кількість створених managed WAF rules не означає відсутності всіх автоматичних захистів Cloudflare.

## Виконання після окремого погодження

- Після merge цього PR дочекатися успішного Pages для фактичного merge SHA, перевірити matching Worker bundle, manifest, revision і опубліковані байти за [політикою кешу](cloudflare-cache-policy.md). Документаційний PR не дозволяє пропускати paired release.
- Зняти й зберегти повні правила відповідних фаз, включно з двома кандидатами, їхніми діями, виразами, статусами та порядком. Повторно підтвердити саме наведені ID, `Disabled` і завершені часові межі. При розбіжності зупинитися до нового плану.
- Видалити лише `82cfe4118ae24b1abbd6d67ec3538275`, перечитати redirect rules і перевірити HTML/Markdown; потім видалити лише `ec56d2a0eb8a4a9d922c04087806f8e3`, перечитати response rules і повторити перевірки. Не замінювати цілий ruleset та не змінювати порядок активних правил. У разі регресії зупинитися, відновити збережене визначення у вимкненому стані та попередній порядок; відновлений запис може отримати новий ID.
- Порівняти фактичний Pages inventory з попередньою опублікованою версією та виконати лише сформовані URL/tag batches і Worker Cache API prefix purge. Видалення двох вимкнених записів саме по собі не потребує Purge Everything; однак новий paired реліз може вимагати окремої інвалідації revision-залежних Worker-ключів. Звірити purge з фактичним manifest, не припускати порожній список.
- Перевірити UA/EN HTML та Markdown, negotiated і прямі адреси, MIME, revision, фактичні байти проти артефакту з лише незалежно підтвердженими винятками Cloudflare, 404 і MCP. Перевірити публічний HTML/JSON та версійовану статику, query isolation, TTL у control plane і `MISS → HIT`, а також ізоляцію сусіднього шляху після точкового purge. Фіксувати результати, а не лише успішне натискання purge.
- Виконати `scripts/check_authorization_edge.py` для порожнього й фіктивного Authorization та публічних контролів; підтвердити 403/no-store, відсутність доступу до origin і працездатний публічний кеш. Перевірити Web Analytics у браузері та повідомити окремо про невиконані перевірки. Не використовувати реальні credentials.

Це не оптимізація HTML-сторінок. Якщо аудит пізніше покаже потребу змінювати їхню продуктивність, кожна мовна сторінка потребує власного попереднього дозволу та приймання за правилами проєкту.
