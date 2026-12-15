# Подготовка к App Store

Срез на 15 декабря 2026 года для исходников **0.4.3+38**. Это план отдельного
iOS-выпуска: Android-версия передана в модерацию RuStore, решение ещё ожидается.
Одобрение RuStore не подтверждает соответствие требованиям Apple.

Проверка ниже основана на чтении кода и официальных правил. Подписанный iOS
archive, App Store Connect, TestFlight и сценарии на iPhone/iPad не проверялись.
Успешное прохождение App Review не гарантируется.

## Что закрыть до подачи

| Приоритет | Что подтверждено исходниками | Что нужно сделать и проверить |
| --- | --- | --- |
| Исправить | В настройках есть выход, но нет удаления аккаунта. `AuthRepository` не содержит метода удаления; в identity API найденные DELETE относятся к подпискам/блокировке пользователей, не к собственному аккаунту. | Добавить удаление из настроек, серверную обработку связанных данных и отзыв сессий; проверить синтетический аккаунт. Чат или письмо в поддержку вместо этого недостаточны. |
| Исправить | Checkout Travel+ содержит демонстрационные реквизиты и редактируемые поля карты/CVC. Нажатие покупки только сообщает о её недоступности. | До iOS-подачи убрать незавершённую форму оплаты; текущую доступность обозначить честно. Реальной оплаты подписки сейчас нет. |
| Проверить | Есть жалоба на маршрут и комментарий, блокировка профиля. Полнота жалоб для статьи и отзыва этим анализом не подтверждена. | Пройти все типы UGC: фильтрация, жалоба, реакция оператора, блокировка и контакты. Проверить последствия блокировки двумя аккаунтами. |
| Проверить | Политика описывает AI-обработку. Отдельное разрешение перед отправкой персональных данных внешнему AI в просмотренном UI не найдено. | Зафиксировать payload и получателя; при передаче персональных данных получить явное информированное разрешение до отправки и обеспечить отказ. |
| Проверить archive | App-level `PrivacyInfo.xcprivacy` и его включение в Xcode project не найдены; в зависимостях есть Flutter, FirebaseMessaging, geolocator и image_picker. | Проверить manifests приложения/SDK и required-reason APIs в готовом archive, сформировать Xcode Privacy Report. Отсутствие app-level файла само по себе не доказывает отсутствие SDK manifests. |
| Проверить iOS | Purpose strings для фото/видео, камеры/QR, микрофона и геолокации присутствуют. | Проверить предоставление/отказ разрешений, съёмку, карты, APNs/push, deep links, offline и обновление сессий на iOS. |
| Подготовить review | Сервер поддерживает отдельный доступ проверяющего; iOS-вход этой проверкой не выполнялся. | Проверить доступ в точной iOS-сборке и предоставить инструкции в приватной Review Information. Учётные данные не публикуются в репозитории. |
| Заполнить | Формы App Store Connect, права на фотографии и фактический iOS archive не проверены. | Согласовать privacy labels с реальным data flow приложения/SDK, пройти анкету возраста, подготовить действующие support/privacy URL и снимки реальных iPhone/iPad-сценариев. |

Официальные основания:
[удаление аккаунта, 5.1.1(v)](https://developer.apple.com/help/app-review/guideline-reference/5-1-1-account-deletion),
[UGC, 1.2](https://developer.apple.com/app-store/review/guidelines/#user-generated-content),
[передача данных, 5.1.2](https://developer.apple.com/app-store/review/guidelines/#data-use-and-sharing),
[SDK requirements](https://developer.apple.com/support/third-party-SDK-requirements/),
[App privacy details](https://developer.apple.com/app-store/app-privacy-details/),
[полнота доступа для App Review](https://developer.apple.com/help/app-review/before-submitting-for-review/complete-review).

## Где проверять в коде

- Настройки и выход: [settings_account_screens.dart](https://gitlab.com/travel-platform2/tourism-mobile/-/blob/64a7484b7a7bae86dbde86e3b92205afa8b01288/lib/features/settings/presentation/settings_account_screens.dart).
- Контракт авторизации: [auth_repository.dart](https://gitlab.com/travel-platform2/tourism-mobile/-/blob/64a7484b7a7bae86dbde86e3b92205afa8b01288/lib/features/auth/domain/auth_repository.dart).
- Незавершённая оплата: [settings_travel_plus_checkout_screen.dart](https://gitlab.com/travel-platform2/tourism-mobile/-/blob/64a7484b7a7bae86dbde86e3b92205afa8b01288/lib/features/settings/presentation/settings_travel_plus_checkout_screen.dart).
- Жалоба на маршрут: [route_details_screen.dart](https://gitlab.com/travel-platform2/tourism-mobile/-/blob/64a7484b7a7bae86dbde86e3b92205afa8b01288/lib/features/routes/presentation/route_details_screen.dart).
- Жалоба на комментарий: [article_comments_section.dart](https://gitlab.com/travel-platform2/tourism-mobile/-/blob/64a7484b7a7bae86dbde86e3b92205afa8b01288/lib/features/articles/presentation/article_comments_section.dart).
- Блокировка: [profile_screen.dart](https://gitlab.com/travel-platform2/tourism-mobile/-/blob/64a7484b7a7bae86dbde86e3b92205afa8b01288/lib/features/profile/presentation/profile_screen.dart).
- Политика: [legal_documents.dart](https://gitlab.com/travel-platform2/tourism-mobile/-/blob/64a7484b7a7bae86dbde86e3b92205afa8b01288/lib/features/settings/domain/legal_documents.dart).
- Разрешения iOS: [Info.plist](https://gitlab.com/travel-platform2/tourism-mobile/-/blob/64a7484b7a7bae86dbde86e3b92205afa8b01288/ios/Runner/Info.plist).
- Зависимости iOS: [Podfile.lock](https://gitlab.com/travel-platform2/tourism-mobile/-/blob/64a7484b7a7bae86dbde86e3b92205afa8b01288/ios/Podfile.lock).

Ссылки на код ведут в GitLab и могут требовать доступа. Ссылки отражают пути в исходниках; актуальность выводов нужно повторно проверить
по SHA конкретной iOS-сборки после исправлений.

## План подписки и ЮKassa

Оплата подписки **пока не подключена**. Планируется ЮKassa для допустимых
Android/web-сценариев. Для продажи цифровых возможностей Travel+ базовый путь
iOS — **StoreKit / In-App Purchase** с серверной проверкой прав.

ЮKassa не заменяет IAP автоматически. Внешние ссылки/оплаты зависят от страны
витрины, категории приложения, применимых исключений и entitlement; для US
действуют отдельные условия. До выбора стран распространения нельзя обещать
единый checkout для Android, web и iOS.
[Apple 3.1.1–3.1.3](https://developer.apple.com/app-store/review/guidelines/#in-app-purchase).

В будущей реализации нужны раздельные платёжные адаптеры и общая серверная
модель прав: проверенные уведомления, идемпотентность, возвраты, отмена,
истечение, восстановление покупок и синхронизация устройств. PAN/CVC не должны
попадать в собственный backend, журналы или аналитику. Покупки реальных услуг
вне приложения оцениваются отдельно от цифровой подписки.

Наличие статей и видео не делает приложение автоматически reader app:
применимость этого исключения не установлена.
[Определение Apple](https://developer.apple.com/support/reader-apps/).

## Вспомогательный справочник

Ранее выбранный репозиторий:
[mjmirza/app-store-compliance](https://github.com/mjmirza/app-store-compliance).
Прочитанная локальная версия: **2.5.5**, commit
`7732af989fe388f4537e707384bf3b2b62906570`.

Он помогает составлять проверки, но не заменяет официальные правила Apple.
Сторонние hooks, установщики и скрипты в рамках этой проверки не запускались.
Результат автоматического сканера не является решением App Review.
