## [2.1.1](https://github.com/aleksanderbl29/ha-techem/compare/v2.1.0...v2.1.1) (2026-12-13)


### Bug Fixes

* **branding:** add radiator icon for Techem ([10b459f](https://github.com/aleksanderbl29/ha-techem/commit/10b459f1e94ee321ac944b143dba0be03a0be1e1))

# [2.1.0](https://github.com/aleksanderbl29/ha-techem/compare/v2.0.0...v2.1.0) (2026-12-13)


### Features

* **devices:** add new rooms automatically and remove stale devices ([#6](https://github.com/aleksanderbl29/ha-techem/issues/6)) ([02d4f95](https://github.com/aleksanderbl29/ha-techem/commit/02d4f95eb446382c2ecf97377ffbe2ec101d7236))
* **sensor:** give each room its own device ([#2](https://github.com/aleksanderbl29/ha-techem/issues/2)) ([08aa05b](https://github.com/aleksanderbl29/ha-techem/commit/08aa05b3752eef7bd3986e37d97a828a14bf6993)), closes [#4](https://github.com/aleksanderbl29/ha-techem/issues/4) [#5](https://github.com/aleksanderbl29/ha-techem/issues/5) [#6](https://github.com/aleksanderbl29/ha-techem/issues/6) [#7](https://github.com/aleksanderbl29/ha-techem/issues/7) [#8](https://github.com/aleksanderbl29/ha-techem/issues/8) [#1](https://github.com/aleksanderbl29/ha-techem/issues/1)
* **statistics:** track daily heat cost allocator readings ([#7](https://github.com/aleksanderbl29/ha-techem/issues/7)) ([b57a683](https://github.com/aleksanderbl29/ha-techem/commit/b57a6833f3892e08a2a0b3ccc31466e21bea0f23))

# [2.0.0](https://github.com/aleksanderbl29/ha-techem/compare/v1.0.0...v2.0.0) (2026-12-12)


### Bug Fixes

* **manifest:** use Home Assistant’s Requests version for the setup wizard ([eb41594](https://github.com/aleksanderbl29/ha-techem/commit/eb41594311091f0900e80b3c589560e3b08d6ef6))
* **sensor:** include the meter number in meter sensor names ([593b0ac](https://github.com/aleksanderbl29/ha-techem/commit/593b0ace37030b8fab5823b6ef8fcf6751b197c6))


### Features

* **api:** add async client with rotating token auth ([ee72ab6](https://github.com/aleksanderbl29/ha-techem/commit/ee72ab659234c7bb56425fe0735ceffd89530037))
* **api:** add typed models for resident API responses ([245503b](https://github.com/aleksanderbl29/ha-techem/commit/245503bb50c56030f95e2c386fd1ed444e3323ed))
* **config-flow:** discover tenancies after sign-in instead of asking for an object ID ([8230780](https://github.com/aleksanderbl29/ha-techem/commit/8230780629580d7ab77b22efd2e489e69f93feee))
* **coordinator:** poll tenancy consumption through one coordinator ([69bccfc](https://github.com/aleksanderbl29/ha-techem/commit/69bccfcfbbff67ed777cf68fbb528bfe669824d6))
* **migration:** migrate GraphQL config entries in place ([ae8c547](https://github.com/aleksanderbl29/ha-techem/commit/ae8c547bf8d908afa77ba54f7ac8d41958ec6276))
* **sensor:** build sensors from REST readings with entity descriptions ([f2663ba](https://github.com/aleksanderbl29/ha-techem/commit/f2663bada96cca926c2a0b1fc45384687aa0cd92))


### BREAKING CHANGES

* **config-flow:** the integration signs in to the Techem resident REST API and
finds the home itself. Entries from 1.x are migrated, but sensor names change.
