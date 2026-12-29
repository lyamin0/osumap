<h1 align="center"><img src="assets/mark.svg" width="38" height="38" align="absmiddle" alt=""> osumap</h1>

<p align="center">Выбирайте отдельные сложности или целую подборку карт для osu!stable.</p>

<p align="center">
  <a href="https://github.com/lyamin0/osumap/actions/workflows/build.yml"><img src="https://github.com/lyamin0/osumap/actions/workflows/build.yml/badge.svg?branch=main" alt="Build"></a>
  <a href="https://github.com/lyamin0/osumap/releases/latest"><img src="https://img.shields.io/github/v/release/lyamin0/osumap?label=Release&amp;color=e887a0" alt="Release"></a>
  <a href="https://github.com/lyamin0/osumap/releases"><img src="https://img.shields.io/github/downloads/lyamin0/osumap/total?label=Downloads&amp;color=4588ce" alt="Downloads"></a>
  <img src="https://img.shields.io/badge/Platform-Windows%20x64-0078d4" alt="Platform Windows x64">
  <img src="https://img.shields.io/badge/Python-3.13-7254bc" alt="Python 3.13">
  <a href="LICENSE"><img src="https://img.shields.io/github/license/lyamin0/osumap?label=License&amp;color=28a745" alt="License"></a>
</p>

<p align="center">
  <a href="https://github.com/lyamin0/osumap/releases/latest/download/osumap-Setup.exe"><img src="docs/install-ru.svg" height="44" alt="Установить для Windows"></a>&nbsp;
  <a href="README.md"><img src="docs/en.svg" height="44" alt="English"></a>
</p>

<p align="center"><sub>Windows x64 &nbsp; · &nbsp; <a href="https://github.com/lyamin0/osumap/releases/latest/download/osumap.exe">Портативный EXE</a> &nbsp; · &nbsp; <a href="https://github.com/lyamin0/osumap/releases">Все версии</a> &nbsp; · &nbsp; <a href="https://github.com/lyamin0/osumap/issues">Сообщить об ошибке</a></sub></p>

![Подборка с тремя выбранными наборами и панелью импорта](docs/selection-ru.png)

## Первый запуск

> Поиск работает и без интернета. Для скачивания и импорта новых карт нужен доступ хотя бы к одному зеркалу.

1. [Скачайте osumap-Setup.exe](https://github.com/lyamin0/osumap/releases/latest/download/osumap-Setup.exe) и выберите папку установки. Мастер предложит создать ярлык на рабочем столе. Понадобится **osu!stable** для Windows. Python уже входит в сборку. Чтобы включить русский язык, нажмите **RU** в правом верхнем углу.
2. Дождитесь проверки папки Songs. Если приложение не нашло игру, откройте **Подборка → Фильтры → Папка osu!** и укажите папку с `osu!.exe`.
3. Нажмите **↓** в строке карты для быстрого импорта. Чтобы выбрать несколько сложностей, отметьте карту и нажмите на её название в панели **Выбранные**. Затем нажмите **Скачать и импортировать**.

**Обновления.** При запуске и каждые шесть часов osumap проверяет стабильные релизы на GitHub. Для ручной проверки нажмите «Обновления». Когда появится плашка, нажмите «Обновить». Приложение само скачает и проверит файл, установит обновление и перезапустится. Портативная версия обновится в той же папке.

**Нужно ровно 100 карт?** Нажмите **Количество**, введите `100` и запустите импорт. osumap сохранит ваш выбор и доберёт остальные наборы по фильтрам. При сортировке **Больше игр** в подборку сначала попадут самые популярные карты. Установленные наборы пропускаются, даже если снять галочку **Скрыть установленные**.

## Поиск карт

| Подборка | Фарм |
| --- | --- |
| [![Фильтры и сортировка по числу игр](docs/browse-ru.png)](docs/browse-ru.png) | [![Фарм с фильтрами по PP, звёздам, BPM и длине](docs/farm-ru.png)](docs/farm-ru.png) |
| Выберите режим, статусы, звёзды, BPM и длину. Нажмите на звёзды в строке карты, чтобы увидеть AR, OD, CS и максимальное комбо. | Сравнивайте сложности osu!standard по модам, длине и оценке PP. Нажмите **PP 99%** или **Проходы** для сортировки. Повторный клик меняет порядок. |

Во вкладке «Фарм» есть отдельный фильтр «Скрыть установленные». Он не зависит от настройки в «Подборке» и сохраняется после перезапуска.

Введите `1 30`, чтобы получить `1:30`, или укажите `90` секунд. Числовые фильтры применяются автоматически после паузы в наборе. Приложение оценивает PP за полное комбо с точностью 99%. В подборке расчёт идёт без модов, в фарме учитываются моды из строки карты.

## Автоматические коллекции

После импорта osumap добавляет выбранные сложности в коллекции osu!stable. Настройка **Подборка → Фильтры → Коллекции** включена по умолчанию.

| Откуда добавили сложность | Коллекция в игре |
| --- | --- |
| Подборка | `osu-maps` |
| Фарм | `farm-osu-maps` |

**Как увидеть карты в игре.** Закройте osu!, оставьте osumap открытым и дождитесь сообщения «Коллекции обновлены». Снова запустите игру и выберите **Group → Collections** в списке песен. Если закрыть osumap раньше, приложение сохранит очередь и продолжит при следующем запуске.

При обновлении с 1.0.4 osumap сверяет историю загрузок с папкой `Songs`. Старые карты попадают в `osu-maps`. Если история не содержит ID выбранных сложностей, добавляются все установленные сложности этого набора. Приложение пропускает дубликаты и сохраняет предыдущую версию `collection.db` рядом с оригиналом в файле `collection.db.osumap.bak`.

## Загрузки и хранение

- **Загрузка** идёт по три набора одновременно. Если один архив скачивается медленно, osumap может проверить скорость другого зеркала на первых 128 КиБ и переключиться на него. Если до конца загрузки ещё долго, приложение может задействовать три потока даже для архивов меньше 4 МиБ. Для этого зеркало должно поддерживать запросы по диапазонам и проверку версии файла.
- **Фарм** сохраняет список карт на сутки. Если сервер недоступен, приложение использует последнюю сохранённую копию. Для скачивания карт нужен интернет.
- **Быстрый импорт** импортирует только сложность из строки. Для нескольких сложностей нажмите **Скачать и импортировать** в боковой панели. Чтобы сравнить звёзды с «Фармом», включите в игре те же моды.
- **Резервный поиск** при сбое [osu.direct](https://osu.direct/) проверяет [Sayobot](https://osu.sayobot.cn/) и [Mino](https://catboy.best/), затем повторяет запрос меньшей порцией. Если серверы недоступны, поиск продолжится по встроенному каталогу из более чем 62 000 наборов, включая Ranked, Approved, Qualified и Loved. Поиск учитывает теги, названия, авторов и сложности. Каждый новый поиск снова проверяет доступность серверов.
- **Очередь** показывает прогресс, скорость и оставшееся время. Можно поставить загрузки на паузу, отменить всё или повторить неудачные попытки. В **Истории** хранится до 5 000 записей.
- **Видео** по умолчанию отключено. Зеркало отдаёт набор целиком. Перед импортом osumap оставляет выбранные сложности и общие ресурсы песни.
- **Временные архивы** хранятся в `%USERPROFILE%\Downloads\osumap`. После проверки распакованных файлов в Songs приложение удаляет архив. Очередь и история хранятся в `%LOCALAPPDATA%\osumap\queue.sqlite`.

<details>
<summary><strong>Сборка из исходников</strong></summary>

Откройте PowerShell в корне проекта. Нужен Python 3.13 для Windows x64.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe osumap.py
```

Чтобы собрать портативный файл `dist\osumap.exe`, закройте приложение и выполните команду.

```powershell
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm osumap.spec
```

Для сборки установщика откройте `osumap.iss` в Inno Setup 7 и выберите **Build → Compile**. Установщик появится в `release\osumap-Setup.exe`.

</details>

## Источники и инструменты

Каталог · [osu.direct](https://osu.direct/) &nbsp; / &nbsp; Рейтинг · [osu-pps](https://github.com/grumd/osu-pps) &nbsp; / &nbsp; Карты и обложки · [osu!](https://osu.ppy.sh/) &nbsp; / &nbsp; Архивы · [Nerinyan](https://nerinyan.moe/), [Sayobot](https://sayobot.cn/), [osu.direct](https://osu.direct/)

[Qt for Python](https://doc.qt.io/qtforpython-6/) · [rosu-pp-py](https://github.com/MaxOhn/rosu-pp-py)

Независимый проект сообщества. Ещё один проект автора — [osurender](https://github.com/lyamin0/osu-render).

## Лицензия

Исходный код osumap распространяется по [лицензии MIT](LICENSE) © 2026 lyamin0.

Шрифты [Inter](assets/fonts/Inter-OFL.txt) и [Manrope](assets/fonts/Manrope-OFL.txt) распространяются по лицензии SIL Open Font License 1.1.
