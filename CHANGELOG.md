# Changelog

## [2.3.0](https://github.com/despokd/homeassistant-zenkit/compare/v2.2.0...v2.3.0) (2026-12-18)


### Features

* add API host sensor and alternate email addresses ([#116](https://github.com/despokd/homeassistant-zenkit/issues/116)) ([98de736](https://github.com/despokd/homeassistant-zenkit/commit/98de73639ff2a82667b722b06c0604eef99eeb19))
* show completed items for 7 days by default and change the host in the options ([#120](https://github.com/despokd/homeassistant-zenkit/issues/120)) ([13328ce](https://github.com/despokd/homeassistant-zenkit/commit/13328cea6b33a804102af9588dcffe351270eb07))
* use Zenkit's current wordmark in the brand logos ([#118](https://github.com/despokd/homeassistant-zenkit/issues/118)) ([0e30396](https://github.com/despokd/homeassistant-zenkit/commit/0e30396885feb120e33f65aa81f371a4fcd91247))


### Bug Fixes

* keep the lists when Zenkit answers a rejected key with no workspaces ([#117](https://github.com/despokd/homeassistant-zenkit/issues/117)) ([99a0ba5](https://github.com/despokd/homeassistant-zenkit/commit/99a0ba58adc2100c19a3a0e34861cf3ec2bb0750))
* use app.zenkit.com as API host and make the host configurable ([#113](https://github.com/despokd/homeassistant-zenkit/issues/113)) ([a1b01d8](https://github.com/despokd/homeassistant-zenkit/commit/a1b01d8bf1c1d67854b961d7c1b432c0888e0673))


### Performance Improvements

* sync only the changed entries of each list ([#122](https://github.com/despokd/homeassistant-zenkit/issues/122)) ([0fd7d9f](https://github.com/despokd/homeassistant-zenkit/commit/0fd7d9fb797c15b679233bedd10212c71a9b466f))

## [2.2.0](https://github.com/despokd/homeassistant-zenkit/compare/v2.1.0...v2.2.0) (2026-12-06)


### Features

* add a reauth flow for an invalid API key ([#101](https://github.com/despokd/homeassistant-zenkit/issues/101)) ([f0da92c](https://github.com/despokd/homeassistant-zenkit/commit/f0da92c885d52ff9602e8e5813873344f063726c))
* choose list types and the Assist shopping list during setup ([#103](https://github.com/despokd/homeassistant-zenkit/issues/103)) ([753dd5d](https://github.com/despokd/homeassistant-zenkit/commit/753dd5daa7283d273253770deab5f068ced74d15))
* defer the next poll after rate limiting with Retry-After ([#100](https://github.com/despokd/homeassistant-zenkit/issues/100)) ([465407f](https://github.com/despokd/homeassistant-zenkit/commit/465407f8b4f3488bd4ae92658089826f8eec7b29))
* list Zenkit under Calendars & to-dos in the Marketplace ([#91](https://github.com/despokd/homeassistant-zenkit/issues/91)) ([fe7639b](https://github.com/despokd/homeassistant-zenkit/commit/fe7639b0c11bbe0660d1225321a6bb3478492566))
* log an unreachable Zenkit at info level ([#99](https://github.com/despokd/homeassistant-zenkit/issues/99)) ([24ec0ee](https://github.com/despokd/homeassistant-zenkit/commit/24ec0ee9718cdfa185aefd6715c48e51949df6b0))
* show recently completed items with TodoItem.completed ([#108](https://github.com/despokd/homeassistant-zenkit/issues/108)) ([2cc722d](https://github.com/despokd/homeassistant-zenkit/commit/2cc722d52b70afd616692a5907e58504fd4e5705))


### Bug Fixes

* raise translated errors from config entry unload and migration ([#105](https://github.com/despokd/homeassistant-zenkit/issues/105)) ([119c638](https://github.com/despokd/homeassistant-zenkit/commit/119c6386ce2c96ffe8ebd449222b4944e0986c1d))
* stop using DeviceInfo as a dict for Home Assistant 2026.12 ([#88](https://github.com/despokd/homeassistant-zenkit/issues/88)) ([747f453](https://github.com/despokd/homeassistant-zenkit/commit/747f453ef26f99fb5d80a40d164b3392df994574))

## [2.1.0](https://github.com/despokd/homeassistant-zenkit/compare/v2.0.0...v2.1.0) (2026-11-12)


### Features

* choose the synced list types at setup and in the options ([#84](https://github.com/despokd/homeassistant-zenkit/issues/84)) ([c16b7a2](https://github.com/despokd/homeassistant-zenkit/commit/c16b7a225b4f0ec2e9fa77ec6b42dd9e0a9dfd4c))

## [2.0.0](https://github.com/despokd/homeassistant-zenkit/compare/v1.3.0...v2.0.0) (2026-11-12)


### ⚠ BREAKING CHANGES

* require Home Assistant 2026.11.0 and test against the minimum version ([#79](https://github.com/despokd/homeassistant-zenkit/issues/79))

### Features

* add a zenkit.update_entry action ([#72](https://github.com/despokd/homeassistant-zenkit/issues/72)) ([#81](https://github.com/despokd/homeassistant-zenkit/issues/81)) ([68bbfed](https://github.com/despokd/homeassistant-zenkit/commit/68bbfed5b9772e3b65bd7a8f1a27786030a0fe5f))
* reorder to-do items ([#82](https://github.com/despokd/homeassistant-zenkit/issues/82)) ([4e5f6a1](https://github.com/despokd/homeassistant-zenkit/commit/4e5f6a178f243531ad6fff25745a24dccc9cb3c6))
* require Home Assistant 2026.11.0 and test against the minimum version ([#79](https://github.com/despokd/homeassistant-zenkit/issues/79)) ([c260353](https://github.com/despokd/homeassistant-zenkit/commit/c260353581a752206f709bb79c8598833425b499))

## [1.3.0](https://github.com/despokd/homeassistant-zenkit/compare/v1.2.0...v1.3.0) (2026-11-05)


### Features

* send Assist shopping list sentences to a chosen Zenkit list ([#16](https://github.com/despokd/homeassistant-zenkit/issues/16)) ([#67](https://github.com/despokd/homeassistant-zenkit/issues/67)) ([50cd1b0](https://github.com/despokd/homeassistant-zenkit/commit/50cd1b081e89bd4161e145d4a277c4df3682533f))

## [1.2.0](https://github.com/despokd/homeassistant-zenkit/compare/v1.1.0...v1.2.0) (2026-11-05)


### Features

* add zenkit.create_entry action with status, labels, assignees and checklist ([#38](https://github.com/despokd/homeassistant-zenkit/issues/38)) ([#60](https://github.com/despokd/homeassistant-zenkit/issues/60)) ([dfe811e](https://github.com/despokd/homeassistant-zenkit/commit/dfe811ed3c0b90a87ee16a37b6d5d3cc8e6887b7))
* filter completed entries on the Zenkit side ([#62](https://github.com/despokd/homeassistant-zenkit/issues/62)) ([b7703c1](https://github.com/despokd/homeassistant-zenkit/commit/b7703c1a4f194ccf7e189d96ac3383e9c2460abf))


### Bug Fixes

* replace deprecated device_registry.async_get_device ([#59](https://github.com/despokd/homeassistant-zenkit/issues/59)) ([a5c75d6](https://github.com/despokd/homeassistant-zenkit/commit/a5c75d688e91779a9cb94cb1bb934fa61406362c))
* scope list entity unique ids to the config entry ([#58](https://github.com/despokd/homeassistant-zenkit/issues/58)) ([e759d7a](https://github.com/despokd/homeassistant-zenkit/commit/e759d7a5a7e6245ca0f57228654aa4f4bf92b7a3))


### Performance Improvements

* reuse HTTP connections via Home Assistant's aiohttp session ([#35](https://github.com/despokd/homeassistant-zenkit/issues/35)) ([#65](https://github.com/despokd/homeassistant-zenkit/issues/65)) ([98e27fd](https://github.com/despokd/homeassistant-zenkit/commit/98e27fd24f1f55cb684e5bd8345547d3d51dae67))

## [1.1.0](https://github.com/despokd/homeassistant-zenkit/compare/v1.0.1...v1.1.0) (2026-11-05)


### Features

* add a read-only calendar per list with due dates ([#37](https://github.com/despokd/homeassistant-zenkit/issues/37)) ([#48](https://github.com/despokd/homeassistant-zenkit/issues/48)) ([43a3357](https://github.com/despokd/homeassistant-zenkit/commit/43a3357631ec0a7d9ecebdb91eb1f893955d415d))
* add button to force refresh Zenkit data ([#26](https://github.com/despokd/homeassistant-zenkit/issues/26)) ([a5b7041](https://github.com/despokd/homeassistant-zenkit/commit/a5b7041fdfff40ba6181b1a90a0227325143b886))
* add list appearance attributes and translate attribute names ([#42](https://github.com/despokd/homeassistant-zenkit/issues/42)) ([25a2fbe](https://github.com/despokd/homeassistant-zenkit/commit/25a2fbe89dce271265f17bde1e5e854e74d317c6))
* add open, overdue and due today count sensors per list ([#50](https://github.com/despokd/homeassistant-zenkit/issues/50)) ([e72897a](https://github.com/despokd/homeassistant-zenkit/commit/e72897a1b15abb9b2bac1a42c8fe5df9583fb09b)), closes [#46](https://github.com/despokd/homeassistant-zenkit/issues/46)
* add sub-items, dependencies and checklists as todo item details ([#49](https://github.com/despokd/homeassistant-zenkit/issues/49)) ([7d6d781](https://github.com/despokd/homeassistant-zenkit/commit/7d6d781bfa93d9a0e52ad9eab593002888270c6c))
* add workspace and folder attributes to todo lists ([#31](https://github.com/despokd/homeassistant-zenkit/issues/31)) ([3e6ac1b](https://github.com/despokd/homeassistant-zenkit/commit/3e6ac1b0bfac74d99232aabb7391d828bed9d0fa)), closes [#22](https://github.com/despokd/homeassistant-zenkit/issues/22)
* add Zenkit account device, sensors and diagnostics ([#30](https://github.com/despokd/homeassistant-zenkit/issues/30)) ([e352429](https://github.com/despokd/homeassistant-zenkit/commit/e35242902a1c7f0cf8fc5dded912c6a9db6c23b8))
* group entities into list, account and organization devices ([#52](https://github.com/despokd/homeassistant-zenkit/issues/52)) ([136d1ca](https://github.com/despokd/homeassistant-zenkit/commit/136d1ca72e020732e56c3dba588854255d2d156b))
* pick up added, removed and renamed lists without reload ([#36](https://github.com/despokd/homeassistant-zenkit/issues/36)) ([#54](https://github.com/despokd/homeassistant-zenkit/issues/54)) ([49a8232](https://github.com/despokd/homeassistant-zenkit/commit/49a823218b0a1843c52db73d8dad8be54f496da2))
* show items of lists without status field without status ([#41](https://github.com/despokd/homeassistant-zenkit/issues/41)) ([c94b079](https://github.com/despokd/homeassistant-zenkit/commit/c94b0796e7ed7d884c3a82f25000ea064f7a93d2))


### Bug Fixes

* map login network and server errors to cannot_connect ([#28](https://github.com/despokd/homeassistant-zenkit/issues/28)) ([9eb34fe](https://github.com/despokd/homeassistant-zenkit/commit/9eb34fe8e1148f7701c4802777bfe35f1004915a)), closes [#27](https://github.com/despokd/homeassistant-zenkit/issues/27)
