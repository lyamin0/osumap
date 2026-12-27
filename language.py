from PySide6.QtCore import QSettings

ENGLISH = QSettings("osumap","Desktop").value("language","en") == "en"
TEXT = {
    "Моды":"Mods","Проходы":"Passes","Сортировать по PP":"Sort by PP",
    "Нет подходящих карт.":"No matching maps.",
    "Пресеты":"Presets","Стримы":"Streams","Джампы":"Jumps","Фарм PP":"PP farm",
    "Тренировка аима":"Aim practice","Разминка":"Warm-up","С видео":"Include video",
    "игр":"plays","дн.":"days","Карта / исполнитель":"Map / artist",
    "Укажите папку osu!stable с osu!.exe и Songs":"Choose the osu!stable folder containing osu!.exe and Songs",
    "Каталог вернул неожиданный ответ":"Unexpected catalog response",
    "Загрузка прервалась":"Download interrupted",
    "Архив превышает 1 ГБ":"Archive exceeds 1 GB",
    "Не совпадает ID набора или повреждён архив":"Wrong set ID or damaged archive",
    "Слишком большой архив":"Archive too large","Недопустимый путь в архиве":"Invalid archive path",
    "По порядку":"Default","Сначала сложные":"Hardest first","Сначала простые":"Easiest first",
    "По BPM":"By BPM","Больше игр":"Most played","Больше в избранном":"Most favourites",
    "Сначала новые":"Newest first","Сначала старые":"Oldest first","Меньше игр":"Least played",
    "Меньше в избранном":"Fewest favourites","Карта / исполнитель":"Map / artist","Сложность":"Difficulty",
    "Сыграно":"Plays","В избранном":"Favourites","Публикация":"Published","Карта":"Map",
    "Звёзды":"Stars","Избранное":"Favourites","Дата":"Date"," · Загруженные результаты":" · Loaded results",
    "Моды / проходы":"Mods / passes","Длина":"Length","Импорт":"Imported","Сложностей":"Difficulties",
    "Состояние":"Status","Действие":"Action","Открыть на сайте osu!":"Open on osu!",
    "Выбрать сложности":"Select difficulties","Убрать из подборки":"Remove from selection",
    "Установлено":"Installed","В очереди":"Queued","Ожидает":"Waiting","Загрузка":"Downloading",
    "Ошибка":"Error","Передано игре":"Sent to osu!","Передать ещё":"Send again","Убрать":"Remove",
    "Подборка":"Browse","Выбранные":"Selected","Очередь":"Queue","Фарм":"Farm","История":"History",
    "Поиск osu!stable…":"Finding osu!stable…","Все режимы":"All modes","Любая длина":"Any length",
    "До 2 мин":"Under 2 min","2–4 мин":"2–4 min","От 4 мин":"4 min or longer",
    "Скрыть установленные":"Hide installed","Любое":"Any","Любой":"Any","Статус":"Status",
    "Сложность ★":"Difficulty ★","∞ — без ограничения":"∞ — no limit","Игр от":"Min. plays",
    "Дней от":"Min. days","Сбросить":"Reset","Случайный добор":"Random fill","Добор по порядку":"Fill in order",
    "Добор по числу игр":"Fill by play count","Обновить":"Refresh","Папка osu!…":"osu! folder…",
    "Установленные скрыты":"Installed hidden","Фильтры":"Filters","Результаты":"Results",
    "Открыть загрузки":"Open downloads","Название, исполнитель или маппер":"Title, artist or mapper",
    "Найти":"Search","Название, исполнитель, сложность":"Title, artist or difficulty","Пауза":"Pause",
    "Отменить всё":"Cancel all","Повторить ошибки":"Retry failed","Скрыть готовые":"Hide completed",
    "Выбрать загруженные":"Select loaded","Повторить поиск":"Retry search","Загрузить ещё":"Load more",
    "Очистить":"Clear","Отметьте карты в списке слева\nили введите количество ниже.":"Select maps on the left\nor enter a quantity below.",
    "Количество":"Quantity","Количество наборов":"Number of sets","Подобрать":"Fill selection",
    "Скачать и импортировать":"Download and import","Выбрать все":"Select all",
    "Папка osu!stable":"osu!stable folder","Укажите папку osu!stable":"Choose the osu!stable folder",
    "Скачать и открыть в osu!":"Download and open in osu!",
    "Минуты:секунды или секунды. ∞ — без ограничения.":"Minutes:seconds or seconds. ∞ for no limit.",
    "Загружаю сложности…":"Loading difficulties…",
    "Не удалось получить все сложности.":"Could not load all difficulties.",
    "Проверяю карты…":"Checking maps…","Ошибка чтения Songs":"Cannot read Songs",
    "Загружаю результаты…":"Loading results…","Ошибка поиска. ":"Search failed. ",
    "Наборов нет. Измените фильтры.":"No sets found. Adjust filters.","Уже выбрано ":"Already selected ",
    "Доступно всего ":"Available ","Выбрано ":"Selected ","Продолжить":"Resume",
    "Уберите лишние карты из списка или увеличьте количество.":"Remove maps or increase the quantity.",
    "Добавим карты с наибольшим числом игр.":"Fill with the most played maps.",
    "Добавим карты с наименьшим числом игр.":"Fill with the least played maps.",
    "случайно":"at random","по порядку":"in order","Увеличьте количество, чтобы дополнить подборку.":"Increase the quantity to add more maps.",
    "Если ничего не выбрано, карты добавятся случайным образом.":"With an empty selection, maps are picked at random.",
    "Остановить подбор":"Stop filling","Подобрать случайно":"Pick randomly","Дополнить подборку":"Fill selection",
    " наборов":" sets","Снять выбор":"Deselect all","Ошибка загрузки фарма. Откройте вкладку ещё раз.":"Farm data unavailable. Reopen this tab to retry.",
    "Сложность недоступна в каталоге.":"Difficulty unavailable in the catalog.","Импорт в osu!stable":"Import to osu!stable",
    "Приложение уже запущено.":"osumap is already running.","Нажмите на название, чтобы выбрать сложности.":"Click a title to select difficulties.",
    "Загружаю фарм-карты…":"Loading farm maps…","История пока пуста.":"No imports yet.",
    "Записей":"Entries","Вариантов":"Variants","Не удалось удалить архив. Повторим при проверке библиотеки.":"Archive locked. Retrying on the next scan.",
    "Ожидается завершение импорта в Songs.":"Waiting for import into Songs.",
    "Архив изменился после передачи игре и сохранён.":"Archive changed after handoff and was kept.",
    "Selected difficulty missing from archive":"Selected difficulty missing from archive",
    "Выбранной сложности нет в архиве.":"Selected difficulty missing from archive.",
    "Отменены ожидающие и текущие загрузки.":"Pending and active downloads cancelled.",
    "Установлено  ":"Installed  ","Выбранные    ":"Selected    ","Выбранные   ":"Selected   ","Очередь    ":"Queue    ",
}


def tr(text):
    return TEXT.get(text,text) if ENGLISH else text


def swap(text):
    if ENGLISH:
        return tr(text)
    return next((key for key,value in TEXT.items() if value==text),text)
