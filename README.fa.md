<div align="center" dir="rtl">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/PapilioAPI/papilio/main/assets/banner-dark.svg">
    <img src="https://raw.githubusercontent.com/PapilioAPI/papilio/main/assets/banner-light.svg" width="1120" alt="Papilio">
  </picture>
  <h1>Papilio</h1>
  <p dir="ltr">
    <a href="https://github.com/PapilioAPI/papilio/blob/main/CHANGELOG.md"><img alt="Repository version 0.0.2" src="https://img.shields.io/badge/version-0.0.2-2458B8"></a>
    <a href="https://pypi.org/project/papilio-eco/"><img alt="PyPI" src="https://img.shields.io/pypi/v/papilio-eco?color=2458B8"></a>
    <a href="https://t.me/papilio_framework"><img alt="Papilio Telegram channel" src="https://img.shields.io/badge/Telegram-Papilio-26A5E4?logo=telegram&amp;logoColor=white"></a>
    <a href="https://pypi.org/project/papilio-eco/"><img alt="Python 3.11+" src="https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&amp;logoColor=white"></a>
    <a href="https://github.com/PapilioAPI/papilio/blob/main/LICENSE"><img alt="MIT license" src="https://img.shields.io/badge/license-MIT-7C3AED"></a>
  </p>
  <p>
    <a href="https://github.com/PapilioAPI/papilio/tree/main/docs">مستندات</a> ·
    <a href="https://github.com/PapilioAPI/papilio/releases">انتشارها</a> ·
    <a href="https://github.com/PapilioAPI/papilio/blob/main/CHANGELOG.md">تغییرات</a> ·
    <a href="https://github.com/PapilioAPI/papilio/blob/main/CONTRIBUTING.md">مشارکت</a> ·
    <a href="https://github.com/PapilioAPI/papilio/issues">گزارش مشکل</a> ·
    <a href="https://github.com/PapilioAPI/papilio/blob/main/README.md">English</a>
  </p>
</div>

<div dir="rtl">

پروژهٔ پایتون را از اپ‌های مستقل بسازید. کد هر قابلیت در `apps/`، تنظیمات و اتصال ابزارهای مشترک در `platform/` و نقطهٔ شروع هر پردازه در `boot/` قرار می‌گیرد.

## شروع سریع

<div dir="ltr">

```bash
python -m pip install papilio-eco
papilio --version
papilio new orders --api fastapi
cd orders
papilio add app billing --with domain,contracts,services,postgres,api/schemas,cli
papilio add feature refunds --app billing --with api,services,postgres
papilio install --dry-run
papilio install
```

</div>

محیط مجازی پروژهٔ ساخته‌شده را فعال کنید و `orders run api` را اجرا کنید.
حالا [مستندات API](http://127.0.0.1:8000/docs) در دسترس است.

دستور `papilio new orders` در حالت پیش‌فرض یک پروژه با CLI می‌سازد.
با `--api litestar` می‌توانید Litestar را انتخاب کنید. با `--library`
یک کتابخانهٔ بدون CLI و فرایند اجرایی ساخته می‌شود.
پروژهٔ ساخته‌شده برای اجرا به نصب خود فریمورک نیاز ندارد.

## راه‌اندازی پروژه

پیکان‌های پیوسته جهت وابستگی را نشان می‌دهند. پیکان نقطه‌چین نشان‌دهندهٔ
کشف ماژول‌ها در زمان راه‌اندازی است. فقط فرایندهای انتخاب‌شده در Procfile قرار می‌گیرند.

<div dir="ltr">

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

</div>

هر فرایند منابع خودش را مدیریت می‌کند. Providerهای پلتفرم اتصال ابزارها را
برقرار می‌کنند و Provider هر اپ، سرویس را به قراردادش متصل می‌کند.
انتخاب‌های سازنده در `pyproject.toml` و تنظیمات اجرا در `config.yml` و متغیرهای محیطی قرار دارند.

## ساختار هر قابلیت

هر اپ پوشهٔ خودش را زیر `orders/apps/` دارد. هنگام ساخت اپ بخش‌های لازم را
انتخاب می‌کنید. نمودار زیر یک نمونه برای اپ صورتحساب است.

<div dir="ltr">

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

</div>

## انتخاب ابزارها

فقط بخش‌های مورد نیاز را انتخاب کنید. برای پیش‌نمایش هر تغییر از `--dry-run`
استفاده کنید. دستور `add package` وابستگی را ثبت می‌کند. افزودن یک integration
می‌تواند تنظیمات، Provider و نقطهٔ شروع فرایند را هم بسازد.

<div dir="ltr">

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

</div>

## ابزارهای اکوسیستم

دستور `papilio list` گزینه‌های اجرا و امکانات اختیاری بسته‌ها را نشان می‌دهد.

<!-- family:start -->

| بخش | بسته‌ها |
| --- | --- |
| وب و دسترسی | [`papilio-http`](https://github.com/PapilioAPI/papilio-http) · [`papilio-fastapi`](https://github.com/PapilioAPI/papilio-fastapi) · [`papilio-litestar`](https://github.com/PapilioAPI/papilio-litestar) |
| پایگاه داده | [`papilio-sql`](https://github.com/PapilioAPI/papilio-sql) · [`papilio-sqlalchemy`](https://github.com/PapilioAPI/papilio-sqlalchemy) · [`papilio-tortoise`](https://github.com/PapilioAPI/papilio-tortoise) · [`papilio-oxyde`](https://github.com/PapilioAPI/papilio-oxyde) |
| تسک و پیام | [`papilio-taskiq`](https://github.com/PapilioAPI/papilio-taskiq) · [`papilio-celery`](https://github.com/PapilioAPI/papilio-celery) · [`papilio-faststream`](https://github.com/PapilioAPI/papilio-faststream) |
| دادهٔ مشترک و کش | [`papilio-redis`](https://github.com/PapilioAPI/papilio-redis) · [`papilio-cache`](https://github.com/PapilioAPI/papilio-cache) |
| جست‌وجو، بردار و گراف | [`papilio-es`](https://github.com/PapilioAPI/papilio-es) · [`papilio-ts`](https://github.com/PapilioAPI/papilio-ts) · [`papilio-qdrant`](https://github.com/PapilioAPI/papilio-qdrant) · [`papilio-chroma`](https://github.com/PapilioAPI/papilio-chroma) · [`papilio-neo4j`](https://github.com/PapilioAPI/papilio-neo4j) |
| فایل و ذخیره‌سازی | [`papilio-files`](https://github.com/PapilioAPI/papilio-files) · [`papilio-storage`](https://github.com/PapilioAPI/papilio-storage) · [`papilio-docs`](https://github.com/PapilioAPI/papilio-docs) · [`papilio-pdf`](https://github.com/PapilioAPI/papilio-pdf) · [`papilio-image`](https://github.com/PapilioAPI/papilio-image) · [`papilio-av`](https://github.com/PapilioAPI/papilio-av) |
| ابزارهای برنامه | [`papilio-helpers`](https://github.com/PapilioAPI/papilio-helpers) · [`papilio-cli`](https://github.com/PapilioAPI/papilio-cli) · [`papilio-security`](https://github.com/PapilioAPI/papilio-security) · [`papilio-locale`](https://github.com/PapilioAPI/papilio-locale) · [`papilio-tabular`](https://github.com/PapilioAPI/papilio-tabular) |
| محاسبات | [`numpilio`](https://github.com/PapilioAPI/numpilio) · [`wingpilio`](https://github.com/PapilioAPI/wingpilio) |

<!-- family:end -->

گردش‌کارهای تست و انتشار در [Papilio Flow](https://github.com/PapilioAPI/papilio-flow) نگهداری می‌شوند.

برای نگاشت اشیا از [`papilio_helpers.mapper`](https://github.com/PapilioAPI/papilio-helpers/blob/main/docs/mapper.md) استفاده کنید.

برای مجوز مسیرها از [`papilio_http.auth`](https://github.com/PapilioAPI/papilio-http/blob/main/docs/auth.md) استفاده کنید. دستور `papilio add auth` اتصال به سرویس‌های احراز هویت و بررسی دسترسی خودتان را می‌سازد.

برای کار با ZIP و TAR از [`papilio_files.archive`](https://github.com/PapilioAPI/papilio-files/blob/main/docs/archive.md) استفاده کنید. دستور `papilio add package papilio-files --extra archive` پشتیبانی از 7z و Zstandard را اضافه می‌کند.

## نگهداری پروژه

با `papilio doctor` پروژه را آفلاین بررسی کنید. برای نصب ابزارهای توسعه
`papilio install --group dev` و سپس برای بررسی کد `papilio check` را اجرا کنید.
با `papilio reset platform --file boot/config.py` پیش‌نمایش بازیابی را ببینید.
[راهنمای بررسی و بازیابی](https://github.com/PapilioAPI/papilio/blob/main/docs/maintenance.md) محدودهٔ بررسی و پشتیبان‌گیری را توضیح می‌دهد.

با `papilio update --diff` تغییر وابستگی‌ها و با `papilio update --templates --diff`
تغییر قالب‌های اجرایی را جداگانه بررسی کنید. روش بررسی و اعمال تغییرات در
[راهنمای Update](https://github.com/PapilioAPI/papilio/blob/main/docs/update.md) آمده است.

## Agentها و ابزارهای توسعه

راهنمای پروژه را نصب کنید و پیش از اجرای Agent، محدودهٔ کار را ببینید.

<div dir="ltr">

```bash
papilio add agents codex claude --skills
papilio agent doctor codex
papilio agent prompt review --app billing
papilio agent plan feature invoices --app billing --agent codex
papilio add tool graphify ast-grep --dry-run
```

</div>

[راهنمای Agentها و ابزارها](https://github.com/PapilioAPI/papilio/blob/main/docs/agents.md) روش اجرای کار، ادامهٔ نشست،
بازبینی و اعمال تغییرات را توضیح می‌دهد.

## مجوز

کد این پروژه با [مجوز MIT](https://github.com/PapilioAPI/papilio/blob/main/LICENSE) منتشر می‌شود.

</div>
