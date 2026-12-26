TOOLS := $(CURDIR)/.tools
BLOOD ?= $(TOOLS)/blood
PHP ?= $(TOOLS)/php-8.5.7/sapi/cli/php
export BLOOD_CC ?= clang-19
export PHP BLOOD

.PHONY: build check setup test verify allocations zend-test mbstring filter
build:
	echo '64eca06fd298496edcc7b99600f6f7dbee20939b64cfa46b2c255155e76c573d  $(BLOOD)' | sha256sum -c -
	$(BLOOD) build
check:
	$(BLOOD) check
	$(BLOOD) lint
	$(BLOOD) test
setup:
	mkdir -p $(TOOLS)
	cd $(TOOLS) && curl -fLsS https://github.com/anomalyco/blood/releases/download/v0.0.19/blood-0.0.19-linux-x86_64.tar.gz -o blood.tar.gz && echo '1ed9c1a22f26a5de04901a0cd2ac4e5dc86fc74dc1151231d30cc01f88a1b9c8  blood.tar.gz' | sha256sum -c - && tar xzf blood.tar.gz
	cd $(TOOLS) && curl -fLsS https://www.php.net/distributions/php-8.5.7.tar.xz -o php.tar.xz && echo '01ba2ed1c2658dacf91bebc8be6a4885f69b811c7993831fc48e26107ab29985  php.tar.xz' | sha256sum -c - && tar xJf php.tar.xz
	cd $(TOOLS)/php-8.5.7 && ./configure --disable-all --enable-cli --disable-cgi --disable-phpdbg CFLAGS=-O0 && $(MAKE) -j2 sapi/cli/php
	$(MAKE) zend-test mbstring
filter: $(TOOLS)/php-8.5.7/modules/filter.so
$(TOOLS)/php-8.5.7/modules/filter.so: $(TOOLS)/php-8.5.7/sapi/cli/php
	cd $(TOOLS)/php-8.5.7 && $(CC) -O1 -fPIC -shared -DCOMPILE_DL_FILTER=1 -DZEND_ENABLE_STATIC_TSRMLS_CACHE=1 -D_GNU_SOURCE -I. -Imain -IZend -ITSRM -Iext -o $@ $(addprefix ext/filter/,filter.c sanitizing_filters.c logical_filters.c callback_filter.c)
mbstring: $(TOOLS)/php-8.5.7/modules/mbstring.so
$(TOOLS)/php-8.5.7/modules/mbstring.so: $(TOOLS)/php-8.5.7/sapi/cli/php
	cd $(TOOLS)/php-8.5.7 && mkdir -p modules/libmbfl && ln -sf ../../main/php_config.h modules/libmbfl/config.h
	cd $(TOOLS)/php-8.5.7 && $(CC) -O1 -fPIC -shared -DCOMPILE_DL_MBSTRING=1 -DHAVE_MBSTRING=1 -DZEND_ENABLE_STATIC_TSRMLS_CACHE=1 -D_GNU_SOURCE -I. -Imain -IZend -ITSRM -Iext -Imodules -Iext/mbstring -Iext/mbstring/libmbfl -Iext/mbstring/libmbfl/mbfl -o $@ $(addprefix ext/mbstring/,mbstring.c php_unicode.c mb_gpc.c) ext/mbstring/libmbfl/*/*.c
zend-test: $(TOOLS)/php-8.5.7/modules/zend_test.so
$(TOOLS)/php-8.5.7/modules/zend_test.so: $(TOOLS)/php-8.5.7/sapi/cli/php
	cd $(TOOLS)/php-8.5.7 && $(CC) -O1 -fPIC -shared -DCOMPILE_DL_ZEND_TEST=1 -DZEND_ENABLE_STATIC_TSRMLS_CACHE=1 -D_GNU_SOURCE -I. -Imain -IZend -ITSRM -Iext -o modules/zend_test.so $(addprefix ext/zend_test/,fiber.c iterators.c object_handlers.c observer.c test.c zend_mm_custom_handlers.c)
test: check build zend-test mbstring
	python3 harness.py
	python3 harness.py --php
	python3 source_tests.py
	python3 formatted_tests.py
	python3 coercion_tests.py
	python3 object_tests.py
	python3 exception_tests.py
	python3 closure_tests.py
	python3 regressions.py
allocations:
	mkdir -p $(TOOLS)/alloc-test
	cp $(filter-out package.blood,$(wildcard *.blood)) sqlite.c html.c pcre.c digest.c fnmatch.c shift_jis.c $(TOOLS)/alloc-test/
	cp tests/package.blood.in $(TOOLS)/alloc-test/package.blood
	cp tests/alloc.blood.in $(TOOLS)/alloc-test/alloc_tests.blood
	cd $(TOOLS)/alloc-test && BLOOD_NO_VERDICT_CACHE=1 $(abspath $(BLOOD)) test --asan --timeout 90
verify: check build allocations zend-test mbstring
	python3 harness.py all
	python3 harness.py --php all
	python3 source_tests.py
	python3 formatted_tests.py
	python3 coercion_tests.py
	python3 object_tests.py
	python3 exception_tests.py
	python3 closure_tests.py
	python3 regressions.py
	python3 stress.py
