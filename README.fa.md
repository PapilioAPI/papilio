<div align="center">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="assets/ecosystem.png">
    <img src="assets/ecosystem.gif" width="1080" alt="پروانه‌های رنگی اکوسیستم در نشان سفید Papilio به هم می‌رسند.">
  </picture>
  <h1>Papilio</h1>
  <p>فریمورک پایتون برای کنار هم گذاشتن وب، دیتابیس، worker و بقیهٔ ابزارهای Papilio.</p>
  <p><a href="README.md">English</a> · <a href="docs/README.md">مستندات</a> · <a href="CHANGELOG.md">تغییرات</a></p>
</div>

## اجرای پروژه از سورس

نام بسته برای نصب، نام ماژول پایتون و دستور ترمینال هر سه `papilio` هستند.
از پایتون ۳٫۱۱ یا بالاتر و محیطی با دسترسی به wheelهای هماهنگ خانوادهٔ Papilio
استفاده کنید. دستورها را در پوشهٔ فریمورک شروع کنید.

```bash
python -m pip install -e .
papilio --version
papilio new orders --api fastapi
cd orders
papilio add app billing --with domain,contracts,services,postgres,api/schemas,cli
papilio add feature refunds --app billing --with api,services,postgres
papilio install --dry-run
papilio install
```

محیط مجازی پروژهٔ ساخته‌شده را فعال کنید و `orders run api` را اجرا کنید.
حالا [مستندات API](http://127.0.0.1:8000/docs) در دسترس است.

دستور `papilio new orders` در حالت پیش‌فرض یک پروژه با CLI می‌سازد.
با `--api litestar` می‌توانید Litestar را انتخاب کنید. با `--library`
یک کتابخانهٔ بدون CLI و فرایند اجرایی ساخته می‌شود.
پروژهٔ ساخته‌شده برای اجرا به نصب خود فریمورک نیاز ندارد.

## راه‌اندازی پروژه

پیکان‌های پیوسته جهت وابستگی را نشان می‌دهند. پیکان نقطه‌چین نشان‌دهندهٔ
کشف ماژول‌ها در زمان راه‌اندازی است. فقط فرایندهای انتخاب‌شده در Procfile قرار می‌گیرند.

```mermaid
flowchart TD
    entry["app.py"] --> cli["boot/cli.py"]
    cli --> proc["boot/Procfile"]
    cli --> discovery["boot/discovery.py"]
    factories["boot/api.py · stream.py · tasks.py"] --> discovery
    factories --> config["boot/config.py"]
    factories --> container["boot/container.py"]
    container --> discovery
    container --> provider["platform/*/provider.py"]
    config --> settings["platform/*/config.py"]
    discovery -.-> apps["apps/*"]
    provider --> settings
    apps --> platform["platform/*"]
    apps --> libs["Papilio packages"]
    provider --> libs
```

هر فرایند منابع خودش را مدیریت می‌کند. Providerهای پلتفرم اتصال ابزارها را
برقرار می‌کنند و Provider هر اپ، سرویس را به قراردادش متصل می‌کند.
انتخاب‌های سازنده در `pyproject.toml` و تنظیمات اجرا در `config.yml` و متغیرهای محیطی قرار دارند.

## ساختار هر قابلیت

هر اپ پوشهٔ خودش را زیر `orders/apps/` دارد. هنگام ساخت اپ بخش‌های لازم را
انتخاب می‌کنید. نمودار زیر یک نمونه برای اپ صورتحساب است.

```mermaid
flowchart LR
    api["billing/api"] --> contracts["billing/contracts"]
    cli["billing/cli"] --> contracts
    services["billing/services"] --> contracts
    services --> domain["billing/domain"]
    db["billing/postgres"] --> domain
    contracts --> domain
    bindings["billing/providers.py"] --> services
    bindings --> db
```

## انتخاب ابزارها

فقط بخش‌های مورد نیاز را انتخاب کنید. برای پیش‌نمایش هر تغییر از `--dry-run`
استفاده کنید. دستور `add package` وابستگی را ثبت می‌کند. افزودن یک integration
می‌تواند تنظیمات، Provider و نقطهٔ شروع فرایند را هم بسازد.

```bash
papilio list
papilio list tasks
papilio add platform sms --config
papilio add db sqlalchemy:postgres
papilio add storage local
papilio add storage s3 --name receipts
papilio add tasks taskiq --broker nats-jetstream --results redis
papilio add stream nats
papilio add stream outbox
papilio add bot --name support
papilio add package papilio-http --extra search
papilio install --dry-run
```

## ابزارهای اکوسیستم

دستور `papilio list` گزینه‌های اجرا و امکانات اختیاری بسته‌ها را نشان می‌دهد.

| بخش | بسته‌ها |
| --- | --- |
| وب و دسترسی | `papilio-http`, `papilio-fastapi`, `papilio-litestar`, `papilio-auth` |
| پایگاه داده | `papilio-sql`, `papilio-sqlalchemy`, `papilio-tortoise`, `papilio-oxyde` |
| تسک و پیام | `papilio-taskiq`, `papilio-celery`, `papilio-faststream` |
| دادهٔ مشترک و کش | `papilio-redis`, `papilio-cache` |
| جست‌وجو، بردار و گراف | `papilio-es`, `papilio-ts`, `papilio-qdrant`, `papilio-chroma`, `papilio-neo4j` |
| فایل و ذخیره‌سازی | `papilio-files`, `papilio-storage`, `papilio-archive`, `papilio-documents`, `papilio-pdf`, `papilio-image`, `papilio-av` |
| ابزارهای برنامه | `papilio-helpers`, `papilio-cli`, `papilio-security`, `papilio-locale`, `papilio-tabular` |
| نگاشت و محاسبات | `mappilio`, `numpilio`, `wings` |

## نگهداری پروژه

با `papilio doctor` پروژه را آفلاین بررسی کنید. برای نصب ابزارهای توسعه
`papilio install --group dev` و سپس برای بررسی کد `papilio check` را اجرا کنید.
با `papilio reset platform --file boot/config.py` پیش‌نمایش بازیابی را ببینید.
[راهنمای بررسی و بازیابی](docs/maintenance.md) محدودهٔ بررسی و پشتیبان‌گیری را توضیح می‌دهد.

با `papilio update --diff` تغییر وابستگی‌ها و با `papilio update --templates --diff`
تغییر قالب‌های اجرایی را جداگانه بررسی کنید. روش بررسی و اعمال تغییرات در
[راهنمای Update](docs/update.md) آمده است.

## Agentها و ابزارهای توسعه

راهنمای پروژه را نصب کنید و پیش از اجرای Agent، محدودهٔ کار را ببینید.

```bash
papilio add agents codex claude --skills
papilio agent doctor codex
papilio agent prompt review --app billing
papilio agent plan feature invoices --app billing --agent codex
papilio add tool graphify ast-grep --dry-run
```

[راهنمای Agentها و ابزارها](docs/agents.md) روش اجرای کار، ادامهٔ نشست،
بازبینی و اعمال تغییرات را توضیح می‌دهد.

[مشارکت](CONTRIBUTING.md) · [مجوز MIT](LICENSE)
