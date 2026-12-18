# Changelog

## v0.1.1

### English
- Fixed `HTTP 403` errors on live HLS streams caused by forcing global browser impersonation onto CDN playlist requests.
- Kept native `curl_cffi` `User-Agent` / TLS headers coherent inside the local live HLS proxy.
- Fixed error message formatting on the preview card so URLs containing `https://` are stripped cleanly instead of splitting on the first colon.

### Русский
- Исправлена ошибка `HTTP 403` на живых HLS-потоках из-за принудительной глобальной подмены браузера на запросах к CDN-плейлисту.
- Локальный HLS-прокси теперь использует согласованные встроенные заголовки `User-Agent` и TLS-профиль `curl_cffi`.
- Исправлена обрезка текста ошибки на карточке предпросмотра (убрано лишнее разбиение по двоеточию в `https://`).

## v0.1.0

### English
- Desktop GUI and CLI for Windows (`RU` / `EN`, Dark / Light theme).
- Automatic URL analysis with preview thumbnail, title, duration, and quality selector.
- Automatic `H.264 + AAC` compatibility via FFmpeg and `MP3` (`128` / `192` / `320 kbps`) extraction.
- Live broadcast recording with local HLS ring-buffer proxy, ad-free Twitch start, and per-stream `--live-from-start` option.
- **Watch Live** queue mode for offline streams and automatic reconnect + segment stitching until manual **Finish & Save**.
- Persistent download history with missing-file status and per-item removal.
- GitHub Releases update checker and in-app `yt-dlp` updater.

### Русский
- Десктопный интерфейс и CLI для Windows (`RU` / `EN`, тёмная / светлая тема).
- Автоанализ ссылки с обложкой, названием, длительностью и выбором качества.
- Автосовместимость `H.264 + AAC` через FFmpeg и режим извлечения `MP3` (`128` / `192` / `320 kbps`).
- Запись прямых эфиров через локальный буферизующий HLS-прокси, старт Twitch без рекламы и переключатель `--live-from-start` на карточке.
- Режим **Ждать эфир** для оффлайн-каналов и непрерывная запись со склейкой частей до ручного нажатия **Завершить и сохранить**.
- Сохранение истории загрузок между запусками с проверкой наличия файла и точечным удалением.
- Проверка обновлений на GitHub Releases и обновление движка `yt-dlp` из Настроек.
