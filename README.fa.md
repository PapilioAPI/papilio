<div align="center">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="assets/ecosystem.png">
    <img src="assets/ecosystem.gif" width="1080" alt="پروانه‌های رنگی اکوسیستم در نشان سفید Papilio به هم می‌رسند.">
  </picture>
  <h1>Papilio</h1>
  <p>فریمورک پایتون برای کنار هم گذاشتن وب، دیتابیس، worker و بقیهٔ ابزارهای Papilio.</p>
  <p><a href="README.md">English</a> · <a href="docs/README.md">مستندات</a> · <a href="CHANGELOG.md">تغییرات</a></p>
</div>

## اولین برنامه را اجرا کن

قالب پایه با پایتون ۳.۱۳ یا ۳.۱۴، FastAPI و Dishka اجرا می‌شود.
با `papilio add db` می‌توانی SQLAlchemy و SQLite را اضافه کنی.
برای دستورهای integration این راهنما از نسخهٔ ۱٫۰٫۰ یا جدیدتر استفاده کن.

```bash
python -m pip install papilio-framework
papilio new orders
cd orders
python -m pip install -e .
orders run api
```

[مستندات API](http://127.0.0.1:8000/docs) را باز کنید.
با `papilio add app billing` اولین اپ را بسازید.
فرمان‌های CLI و کنترلرها هنگام راه‌اندازی کشف می‌شوند.
[تنظیم و اجرای پروژه](docs/README.md#configure-and-run)

## راه‌اندازی پروژه

هر پیکان پیوسته از فایل مصرف‌کننده به چیزی می‌رود که import می‌کند.
پیکان نقطه‌چین کشف خودکار ماژول‌ها را هنگام راه‌اندازی نشان می‌دهد.
در Procfile فقط فرمان اجرای فرایندها نوشته می‌شود.

```mermaid
flowchart TD
    entry["app.py"] --> boot["bootstrap/cli.py"]
    boot --> run["cli/run.py · Procfile"]
    boot --> discover["bootstrap/discovery.py"]
    factories["bootstrap/api.py · stream.py · tasks.py"] --> discover
    factories --> config["bootstrap/config.py"]
    boot --> config
    config --> settings["platform/*/config.py"]
    factories --> di["bootstrap/container.py"]
    boot --> di
    di --> discover
    di --> providers["platform/*/providers.py"]
    discover -.-> apps["apps"]
    providers --> settings
    apps --> libs["Papilio packages"]
    providers --> libs
```

تنظیمات ابزارهای انتخاب‌شده در `bootstrap/config.py` کنار هم قرار می‌گیرند.
`discovery.py` ماژول‌ها را پیدا می‌کند و `container.py` وابستگی‌ها را جمع می‌کند و هر فرایند کانتینر خودش را می‌سازد و می‌بندد.
برای مثال، اپ دسترسی می‌تواند بررسی توکن را تأمین کند و کنترلر فایل از آن استفاده کند.
برای این کار Platform هیچ‌کدام از این دو اپ را import نمی‌کند.

برای افزودن سرویس و کنترلر، فقط داخل اپ کار کنید. تنظیمات اختصاصی اپ را
می‌توانید با `SettingsProvider` در همان `providers.py` ثبت کنید.
محدودیت درخواست در `platform/api/ratelimit.py` است. در صورت انتخاب Outbox،
`create_app` و `create_relay` در `bootstrap/stream.py` دو فرایند مستقل را می‌سازند.

## ساختار هر قابلیت

این نمونه مسیر فایل‌های یک قابلیت صورتحساب را نشان می‌دهد.
قالب اولیه بخش‌ها را خالی می‌سازد تا پیاده‌سازی را متناسب با نیاز پروژه اضافه کنید.

```mermaid
flowchart LR
    subgraph Modular
        direction TB
        M["apps/billing/api"] --> C["billing/contracts"]
        S["billing/services"] --> C
        I["billing/postgres"] --> D["billing/domain"]
        C --> D
        P["billing/providers.py"] --> S
        P --> I
    end
    subgraph Layered
        direction TB
        A["apps/api/billing.py"] --> B["contracts/billing.py"]
        L["services/billing.py"] --> B
        F["providers/billing.py"] --> L
        F --> G["postgres/billing.py"]
        G --> H["domain/billing.py"]
        B --> H
    end
    subgraph MVC
        direction TB
        X["apps/controllers/billing.py"] --> Y["contracts/billing.py"]
        X --> V["views/billing.py"]
        T["providers/billing.py"] --> U["services/billing.py"]
        U --> Y
        Y --> Z["models/billing.py"]
    end
```

در ساختار ماژولار، فایل‌های هر اپ کنار هم‌اند. در ساختار لایه‌ای، فایل‌های هم‌وظیفه
کنار هم قرار می‌گیرند. در MVC نمایش خروجی از کنترلر جداست.
هنگام اجرا، کنترلر از طریق قرارداد سرویس را صدا می‌زند و Dishka پیاده‌سازی ثبت‌شده
در Provider را به آن می‌دهد. دستور CLI یا Worker هم می‌تواند از همان قرارداد استفاده کند.

## ساختار دلخواهت را انتخاب کن

| معماری | جای کد |
| --- | --- |
| `modular` | هر app یک حوزه زیر `apps/<app>/` دارد و داخل domain، services، API و بخش‌های دیگر فایل‌ها براساس قابلیت نام‌گذاری می‌شوند. |
| `layered` | قابلیت‌ها در لایه‌های مشترک مثل `apps/api/` و `apps/services/` قرار می‌گیرند. |
| `mvc` | controller، model و view مسیرهای جداگانه‌ای زیر `apps/` دارند. |

در هر معماری، تنظیمات و Providerهای هر ابزار در `platform/` قرار می‌گیرند.
راه‌اندازی در `bootstrap/` و فرایندها در `cli/Procfile` تعریف می‌شوند. تست‌های unit، integration
و runtime هم مسیر جدا دارند. [جزئیات معماری‌ها](docs/README.md#select-a-layout-and-add-capabilities)

```bash
papilio add app billing
papilio list integration
papilio list stream
papilio add api search
papilio add integration aiohttp grpc aiogram --dry-run
papilio add cache redis
papilio check --app billing
```

با `papilio list stream`، `papilio list bot` و `papilio list es` نام‌های قابل استفاده در
`add` را ببین. گزینه‌های `dependency` وابستگی‌های پروژه را به‌روز می‌کنند. برای مثال
`papilio add api search` مدل‌های جست‌وجوی HTTP را اضافه می‌کند. گزینه‌های `recipe`
فایل‌های لازم پروژه را هم می‌سازند. برای Provider اختصاصی از `papilio list platform` کمک بگیر.

با `papilio list integration` اتصال‌های آماده را ببین. کش اشتراکی، کلاینت Redis
و تنظیمات را با یک فرمان اضافه می‌کند. پس از تغییر وابستگی‌ها
`python -m pip install -e .` را اجرا کن.
[راهنمای اتصال ابزارها](docs/README.md#select-a-layout-and-add-capabilities)

## ابزارهای اکوسیستم

| حوزه | پکیج | کاربرد |
| --- | --- | --- |
| HTTP | [papilio-api](https://github.com/amupouya/papilio-api) | FastAPI و Litestar، پاسخ و خطای typeدار، صفحه‌بندی و محدودیت نرخ. |
| دیتابیس | [papilio-db](https://github.com/amupouya/papilio-db) | ابزارهای async برای SQLAlchemy، Tortoise و Oxyde همراه provider و مسیر migration بومی. |
| کار پس‌زمینه | [papilio-tasks](https://github.com/amupouya/papilio-tasks) | worker، broker و scheduler با Taskiq، FastStream و Celery. [پیگیری نتیجه در Redis](docs/README.md#track-results-in-redis) برای Taskiq و FastStream. |
| وضعیت مشترک | [papilio-redis](https://github.com/amupouya/papilio-redis) | Redis و Valkey، storeهای typeدار، script و الگوریتم‌های اتمیک. |
| کش | [papilio-cache](https://github.com/amupouya/papilio-cache) | کش حافظه‌ای، Redis و کش لایه‌ای. |
| جست‌وجوی متن | [papilio-search](https://github.com/amupouya/papilio-search) | Elasticsearch و Typesense برای متن، autocomplete، facet و ایندکس. |
| بازیابی برداری | [papilio-vector](https://github.com/amupouya/papilio-vector) | collection، query و ورود داده با Qdrant و Chroma. |
| گراف | [papilio-graph](https://github.com/amupouya/papilio-graph) | Neo4j و الگوریتم‌های گراف و درخت در حافظه. |
| امنیت | [papilio-security](https://github.com/amupouya/papilio-security) | پسورد، JWT، MFA، امضا و رمزنگاری. |
| ابزارهای برنامه | [papilio-tools](https://github.com/amupouya/papilio-tools) | تنظیمات typeدار، discovery، اعتبارسنجی، mapping و اجرای کار در thread یا process. |
| تبادل داده | [papilio-tabular](https://github.com/amupouya/papilio-tabular) | ابزارهای typeدار برای Excel، CSV، TSV و JSONL. |
| زبان و تقویم | [papilio-locale](https://github.com/amupouya/papilio-locale) | عملیات زبانی، قالب‌بندی و تقویم‌ها. |
| رابط ترمینال | [papilio-cli](https://github.com/amupouya/papilio-cli) | نمایش مشترک Rich برای فرمان‌های هر پروژه. |
| انتشار | [papilio-relay](https://github.com/amupouya/papilio-relay) | اعلان انتشار و pull request از GitHub Actions. |

## راهنمای Agentهای پروژه

پاپیلیو ۰٫۳ [راهنماهای پروژه](docs/README.md#project-agent-instructions)
را برای Codex، Claude Code و سایر ابزارهای پشتیبانی‌شده همراه خودش دارد.
هنگام ساخت پروژه می‌توانی Agentهای مورد استفاده‌ات را انتخاب کنی.
ساخت راهنماها به اینترنت نیاز ندارد.

```bash
papilio new orders --agent codex --agent claude
```

پوشهٔ `orders/` را در یک نشست تازه باز کن. ساخت راهنماها اختیاری است و
نصب ابزارها جداگانه انجام می‌شود.

## ابزارهای توسعه

برای دنبال کردن ارتباط ماژول‌ها Graphify و برای جست‌وجوی ساختاری ast-grep
را نصب کن.

```bash
papilio add tool graphify ast-grep
papilio tool graphify --help
```

ابزارها در محیط محلی پروژه نصب می‌شوند. Graphify می‌تواند فقط کد یک اپ
یا یک لایه را ایندکس کند.
[دستورات بومی ابزارها](docs/README.md#install-optional-development-tools)

## نگهداری پروژه

[اجرای تست‌ها](docs/README.md#verify-the-generated-app) · [بررسی یک محدوده](docs/README.md#check-part-of-a-project) · [بازیابی platform](docs/README.md#recover-starter-platform-files) · [مشارکت](CONTRIBUTING.md) · [مجوز MIT](LICENSE)

## انتخاب وب‌فریمورک و افزودن امکانات

برای ساخت پروژه با Litestar از `papilio new orders --api litestar` استفاده کن.
پیش‌فرض FastAPI است. قبل از اعمال تغییرات می‌توانی خروجی هر دستور را با
`--dry-run` بررسی کنی.

```bash
papilio add platform sms
papilio add db postgres
papilio add security passwords
papilio add storage local
papilio add storage s3
papilio add stream nats
papilio add stream outbox
papilio add tasks nats-jetstream --results redis
papilio add bot
python -m pip install -e .
orders config validate
orders inspect providers
orders doctor
```

برای افزودن سرویس اختصاصی، مدل تنظیمات و Provider را در `platform/sms`
تکمیل کن. اتصال به تنظیمات نهایی و Dishka را خود Papilio انجام می‌دهد.
[نمونهٔ تنظیمات و اجرای سرویس‌ها](docs/README.md#platform-recipes)
