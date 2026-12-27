"""Opt-in comparisons against an installed, trusted Laravel application."""

import argparse
from contextlib import ExitStack
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory


ILLUMINATE = 'vendor/laravel/framework/src/Illuminate/'
WELCOME = 'resources/views/welcome.blade.php'
HEALTH = ILLUMINATE + 'Foundation/resources/health-up.blade.php'
LOADER = 'vendor/composer/ClassLoader.php'
BOOT = 'vendor/composer/autoload_real.php'
CONTAINER = ['vendor/psr/container/src/ContainerInterface.php', 'Contracts/Container/Container.php',
             'Reflection/Traits/ReflectsClosures.php', 'Container/Container.php']
APPLICATION = [*CONTAINER, 'Macroable/Traits/Macroable.php', 'Contracts/Foundation/Application.php',
               'Contracts/Foundation/CachesConfiguration.php', 'Contracts/Foundation/CachesRoutes.php',
               'vendor/symfony/http-kernel/HttpKernelInterface.php', 'Foundation/Application.php']
PROVIDERS = [
    *APPLICATION, 'Foundation/Configuration/ApplicationBuilder.php', 'Events/EventServiceProvider.php',
    'Support/ServiceProvider.php', 'Log/LogServiceProvider.php', 'Log/Context/ContextServiceProvider.php',
    'Support/Env.php', 'Routing/RoutingServiceProvider.php', 'Foundation/Bootstrap/RegisterProviders.php',
    'Foundation/Http/Middleware/PreventRequestsDuringMaintenance.php',
    'Foundation/Http/Middleware/Concerns/ExcludesPaths.php', 'Collections/Arr.php',
    'Foundation/Support/Providers/RouteServiceProvider.php', 'Support/Traits/ForwardsCalls.php',
    *(f'vendor/phpoption/phpoption/src/PhpOption/{name}.php' for name in ('Option', 'Some', 'None')),
    *(f'vendor/vlucas/phpdotenv/src/Repository/{name}.php' for name in
      ('RepositoryBuilder', 'AdapterRepository', 'RepositoryInterface')),
    *(f'vendor/vlucas/phpdotenv/src/Repository/Adapter/{name}.php' for name in
      ('ServerConstAdapter', 'AdapterInterface', 'ReaderInterface', 'WriterInterface', 'EnvConstAdapter',
       'PutenvAdapter', 'MultiReader', 'MultiWriter', 'ImmutableWriter')),
]
DISPATCHER = [
    'Container/Util.php',
    'Events/Dispatcher.php', 'Support/Traits/ReadsClassAttributes.php',
    'Support/Queue/Concerns/ResolvesQueueRoutes.php', 'Contracts/Events/Dispatcher.php',
]
KERNEL_BASE = [*PROVIDERS, 'Support/InteractsWithTime.php', 'Contracts/Container/ContextualAttribute.php',
               *DISPATCHER, 'Foundation/Configuration/Middleware.php']
COLLECTION = [
    'Collections/Collection.php', 'Collections/Traits/EnumeratesValues.php',
    'Conditionable/Traits/Conditionable.php', 'Collections/Traits/TransformsToResourceCollection.php',
    'Contracts/Support/CanBeEscapedWhenCastToString.php', 'Collections/Enumerable.php',
    'Contracts/Support/Arrayable.php', 'Contracts/Support/Jsonable.php',
]
CONSOLE_KERNEL = [*KERNEL_BASE, 'Foundation/Console/Kernel.php', 'Contracts/Console/Kernel.php', *COLLECTION]
ROUTER = [
    'Routing/Router.php',
    'Support/Traits/Tappable.php', 'Contracts/Routing/BindingRegistrar.php', 'Contracts/Routing/Registrar.php',
    'Routing/RouteCollection.php', 'Routing/AbstractRouteCollection.php', 'Routing/RouteCollectionInterface.php',
]
HTTP_KERNEL = [
    *KERNEL_BASE, *ROUTER, 'Foundation/Http/Kernel.php', 'Contracts/Http/Kernel.php',
    'Auth/Middleware/Authenticate.php', 'Contracts/Auth/Middleware/AuthenticatesRequests.php',
    'Session/Middleware/AuthenticateSession.php', 'Contracts/Session/Middleware/AuthenticatesSessions.php',
    'Auth/AuthenticationException.php',
]
# Load independent contracts and traits explicitly in both runtimes to keep
# the standalone router's Composer candidates under the per-loader ceiling.
PRELOAD = [
    'vendor/psr/container/src/ContainerInterface.php', 'Reflection/Traits/ReflectsClosures.php',
    'Macroable/Traits/Macroable.php', 'Support/Traits/ReadsClassAttributes.php',
    'Contracts/Events/Dispatcher.php', 'Support/Traits/Tappable.php', 'Conditionable/Traits/Conditionable.php',
    'Contracts/Support/Arrayable.php', 'Routing/Contracts/CallableDispatcher.php',
    'Routing/Matching/ValidatorInterface.php', 'Contracts/Support/CanBeEscapedWhenCastToString.php',
    'Contracts/Support/Jsonable.php', 'Contracts/Support/Responsable.php', 'Contracts/Pipeline/Pipeline.php',
    'Routing/RouteCollectionInterface.php', 'Routing/FiltersControllerMiddleware.php',
    'vendor/symfony/http-kernel/Exception/HttpExceptionInterface.php', 'vendor/symfony/routing/RouteCompilerInterface.php',
]
CONSOLE_INPUT = [f'vendor/symfony/console/Input/{name}.php' for name in
                 ('ArgvInput', 'Input', 'RawInputInterface', 'InputInterface',
                  'StreamableInputInterface', 'InputDefinition')]
FINDER = [
    *(f'vendor/symfony/finder/{name}.php' for name in ('Finder', 'Glob', 'SplFileInfo')),
    *(f'vendor/symfony/finder/Iterator/{name}.php' for name in (
        'RecursiveDirectoryIterator', 'ExcludeDirectoryFilterIterator', 'FileTypeFilterIterator',
        'FilenameFilterIterator', 'MultiplePcreFilterIterator', 'PathFilterIterator')),
]
COMPONENTS = {
    'Composer': ([], r'var_dump(get_class($loader), array_keys($GLOBALS["__composer_autoload_files"]));'),
    'Config directory': ([], r'''
        $path = __DIR__.'/config';
        $dir = dir($path);
        while (($entry = $dir->read()) !== false) { var_dump($entry); }
        $dir->rewind();
        var_dump(readdir($dir->handle), ftell($dir->handle), scandir($path));
        $dir->close();'''),
    'Config discovery': ([*APPLICATION, 'Foundation/Bootstrap/LoadConfiguration.php', *FINDER], r'''
        $app = (new ReflectionClass(Illuminate\Foundation\Application::class))->newInstanceWithoutConstructor();
        $app->setBasePath(__DIR__);
        $loader = new Illuminate\Foundation\Bootstrap\LoadConfiguration;
        var_dump((new ReflectionMethod($loader, 'getConfigurationFiles'))->invoke($loader, $app));'''),
    'Finder iterator': (['vendor/symfony/finder/Iterator/RecursiveDirectoryIterator.php',
                         'vendor/symfony/finder/Iterator/ExcludeDirectoryFilterIterator.php',
                         'vendor/symfony/finder/SplFileInfo.php'], r'''
        $it = new Symfony\Component\Finder\Iterator\RecursiveDirectoryIterator(
            __DIR__.'/config', RecursiveDirectoryIterator::SKIP_DOTS);
        foreach ($it as $key => $file) {
            var_dump($key, $file->getFilename(), $file->getRelativePathname(),
                     $file->getRealPath(), $it->hasChildren());
        }
        $it->rewind();
        var_dump($it->current()->getFilename());
        $filtered = new Symfony\Component\Finder\Iterator\ExcludeDirectoryFilterIterator($it, ['app.php']);
        foreach ($filtered as $key => $file) {
            var_dump($key, $file->getRelativePathname(), $filtered->hasChildren());
        }'''),
    'Finder file': (['vendor/symfony/finder/SplFileInfo.php'], r'''
        $file = new Symfony\Component\Finder\SplFileInfo(__DIR__.'/config/app.php', 'config', 'config/app.php');
        var_dump($file->getPath(), $file->getFilename(), $file->getFilenameWithoutExtension(),
                 $file->getRelativePath(), $file->getRelativePathname(), $file->getRealPath(),
                 $file->isFile(), $file->isDir(), $file->getType(), $file->getSize(),
                 $file->getContents() === file_get_contents((string) $file));'''),
    'retry': ([], r'var_dump(retry(3, function($n) { echo $n; if ($n < 3) throw new Exception; return "ok"; }));'),
    'Container': (CONTAINER,
                  r'$app=new Illuminate\Container\Container; $app->instance("key",42); var_dump($app->make("key"));'),
    'Contextual attribute': (['Container/Util.php', 'Contracts/Container/ContextualAttribute.php'], r'''
        function dependency($arg) {}
        $param = new ReflectionParameter('dependency', 0);
        var_dump(Illuminate\Container\Util::getContextualAttributeFromDependency($param),
                 interface_exists(Illuminate\Contracts\Container\ContextualAttribute::class, false));'''),
    'Console input': (CONSOLE_INPUT, r'''
        $input = new Symfony\Component\Console\Input\ArgvInput(['artisan', '--version']);
        var_dump($input->hasParameterOption('--version'), $input->hasParameterOption('--help'));'''),
    'Console output': ([
        *(f'vendor/symfony/console/Output/{name}.php' for name in
          ('ConsoleOutput', 'StreamOutput', 'Output', 'OutputInterface', 'ConsoleOutputInterface')),
        *(f'vendor/symfony/console/Formatter/{name}.php' for name in
          ('OutputFormatter', 'WrappableOutputFormatterInterface', 'OutputFormatterInterface',
           'OutputFormatterStyle', 'OutputFormatterStyleInterface', 'OutputFormatterStyleStack')),
        'vendor/symfony/console/Color.php', 'vendor/symfony/service-contracts/ResetInterface.php',
    ], r'''
        $out = new Symfony\Component\Console\Output\ConsoleOutput;
        var_dump($out->isDecorated());
        $out->writeln('<info>Kin</info>');
        $out->getErrorOutput()->writeln('error');'''),
    'Application paths': (APPLICATION, r'''
        spl_autoload_register(function ($class) { echo $class, "\n"; }, true, true);
        $app = (new ReflectionClass(Illuminate\Foundation\Application::class))->newInstanceWithoutConstructor();
        $app->setBasePath(__DIR__);
        var_dump($app->version(), $app->make('path.bootstrap'), $app->make('path.lang'));'''),
    'Arr': (['Macroable/Traits/Macroable.php', 'Collections/Arr.php'],
            r'var_dump(Illuminate\Support\Arr::get(["a"=>["b"=>42]],"a.b"));'),
    'Str': (['Macroable/Traits/Macroable.php', 'Support/Str.php'],
            r'var_dump(Illuminate\Support\Str::after("hello world"," "));'),
}


def view_times(app, view, compiled, *, expired=False):
    # Laravel treats equal whole seconds as expired. Only touch the private copy.
    original = (app / view).stat().st_mtime_ns // 1_000_000_000
    stamp = original if expired else original + 1
    os.utime(app / compiled, (stamp, stamp))
    return {view: original, compiled: (app / compiled).stat().st_mtime_ns // 1_000_000_000}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('app', type=Path)
    parser.add_argument('--php', required=True, type=Path)
    parser.add_argument('--bootstrap', action='store_true', help='also require bootstrap/app.php (PSR-4 install)')
    parser.add_argument('--kernel', action='store_true', help='also resolve the console and HTTP kernels (partial class map)')
    parser.add_argument('--filter', type=Path, help='PHP 8.5.7 filter.so for path and typed input comparisons')
    parser.add_argument('--pdo-sqlite', type=Path, help='PHP 8.5.7 pdo_sqlite.so for in-memory Eloquent queries')
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument('--defaults', action='store_true', help='compare front controller requests with cached and uncached defaults')
    mode_group.add_argument('--artisan', action='store_true', help='compare the unchanged console entry point with private caches')
    args = parser.parse_args()
    default_providers = args.defaults or args.artisan
    if default_providers and not args.filter:
        parser.error('--defaults and --artisan require --kernel and --filter')
    app = args.app.resolve()
    php = [args.php.resolve(), '-n']
    if args.pdo_sqlite and (not args.filter or default_providers):
        parser.error('--pdo-sqlite requires the --kernel --filter probes')
    if args.filter:
        if not args.kernel:
            parser.error('--filter requires --kernel')
        php.extend(['-d', f'extension={args.filter.resolve(strict=True)}'])
    if subprocess.check_output(php + ['-r', 'echo PHP_VERSION;']) != b'8.5.7':
        parser.error('use a PHP 8.5.7 CLI')

    def directory_entries(folder):
        return json.loads(subprocess.check_output(php + ['-r',
            'echo json_encode(scandir($argv[1], SCANDIR_SORT_NONE), JSON_THROW_ON_ERROR);', folder], cwd=app, env={}))

    units = dict.fromkeys(['vendor/autoload.php', BOOT, LOADER, 'vendor/composer/platform_check.php',
                           'vendor/composer/autoload_static.php'])
    manifest = (app / 'vendor/composer/autoload_files.php').read_text()
    for suffix in re.findall(r"\$vendorDir \. '(/[^']+)'", manifest):
        path = 'vendor' + suffix
        units[path] = BOOT
        if path.endswith('/bootstrap.php'):
            for helper in sorted((app / path).parent.glob('bootstrap[0-9]*.php')):
                units[str(helper.relative_to(app))] = None
    probes = COMPONENTS.copy()
    preloads = {'Router dispatch': PRELOAD}
    if args.bootstrap or args.kernel:
        probes['Bootstrap'] = (PROVIDERS, r'''
            spl_autoload_register(function ($class) { echo $class, "\n"; }, true, true);
            $app = require __DIR__.'/bootstrap/app.php';
            var_dump(get_class($app), $app->version(), $app->make('app') === $app,
                     $app->basePath(), $app->bound('events'), $app->bound('router'),
                     $app->isBooted());''')
    if args.kernel:
        mask = subprocess.check_output(php + ['-r', 'echo umask();'], cwd=app, env={}, timeout=30).decode()
        probes['Cookie prefixes'] = (['Cookie/CookieValuePrefix.php'], r'''
            use Illuminate\Cookie\CookieValuePrefix;
            $key = "fixture\0key";
            $cookie = CookieValuePrefix::create('session', $key).'payload';
            var_dump($cookie, CookieValuePrefix::validate('session', $cookie, ['old', $key]),
                     CookieValuePrefix::validate('other', $cookie, [$key]));''')
        carbon = 'vendor/nesbot/carbon/src/Carbon/'
        probes['Carbon intervals'] = ([carbon + part + '.php' for part in (
            'CarbonInterval', 'CarbonConverterInterface', 'CarbonInterface', 'Constants/UnitValue',
            'Constants/DiffOptions', 'Constants/Format', 'Constants/TranslationOptions',
            'Traits/LocalFactory', 'Traits/IntervalRounding', 'Traits/IntervalStep', 'Traits/MagicParameter',
            'Traits/Mixin', 'Traits/Options', 'Traits/StaticOptions', 'Traits/Localization',
            'Traits/StaticLocalization', 'Traits/ToStringFormat')], r'''
            foreach (['P2DT3M', '-PT5S', 'PT2.125S'] as $duration) {
                $interval = new Carbon\CarbonInterval($duration);
                var_dump($interval->format('%R%d:%i:%s:%F'));
            }''')
        absent = ['.env', 'bootstrap/cache/config.php']
        for path in absent:
            if (app / path).exists() or (app / path).is_symlink():
                parser.error(f'--kernel needs a clean fixture without {path}')
        provider_boot = [
            *PROVIDERS, *DISPATCHER, *COLLECTION, 'Foundation/Bootstrap/BootProviders.php',
            'Container/BoundMethod.php', 'Contracts/Container/ContextualAttribute.php', 'Reflection/Reflector.php',
            'Queue/Queue.php', 'Queue/Attributes/ReadsQueueAttributes.php', 'Support/InteractsWithTime.php',
        ]
        probes['Provider boot'] = (provider_boot, r'''
            $app = new Illuminate\Foundation\Application(__DIR__);
            class SampleProvider extends Illuminate\Support\ServiceProvider {
                public function register() { echo 'register:'; $this->app->instance('answer', 42); }
                public function boot(Illuminate\Contracts\Events\Dispatcher $events) {
                    var_dump($events === $this->app['events'], $this->app['answer']);
                }
            }
            $app->booting(fn() => print('booting:'));
            $app->booted(fn() => print('booted:'));
            $app->register(SampleProvider::class);
            $app->bootstrapWith([Illuminate\Foundation\Bootstrap\BootProviders::class]);
            $app->boot();
            var_dump($app->isBooted());''')
        configuration = [
            *PROVIDERS, *DISPATCHER, 'Foundation/Bootstrap/LoadConfiguration.php', 'Container/BoundMethod.php',
            'Config/Repository.php', 'Contracts/Config/Repository.php', 'Foundation/EnvironmentDetector.php',
            'vendor/symfony/polyfill-mbstring/Mbstring.php',
        ]
        probes['Uncached configuration'] = ([
            *configuration, *COLLECTION, *FINDER, 'Support/DefaultProviders.php', 'Support/Facades/Facade.php',
            'Support/Str.php', 'vendor/voku/portable-ascii/src/voku/helper/ASCII.php',
            'vendor/symfony/polyfill-ctype/Ctype.php',
        ], r'''
            $app = require __DIR__.'/bootstrap/app.php';
            $app->bootstrapWith([Illuminate\Foundation\Bootstrap\LoadConfiguration::class]);
            var_dump($app->configurationIsCached(), $app->environment());
            echo serialize(config()->all());''')
        setup = r'''
            $app = require __DIR__.'/bootstrap/app.php';
            Illuminate\Foundation\Bootstrap\LoadConfiguration::alwaysUse(fn() => [
                'app' => ['env' => 'testing', 'timezone' => 'UTC', 'url' => 'https://example.test/shop']
            ]);'''
        preloads['Environment bootstrap'] = [*PRELOAD, 'Contracts/Config/Repository.php']
        probes['Environment bootstrap'] = ([
            *configuration, 'Foundation/Bootstrap/HandleExceptions.php', 'Support/Str.php',
            'Foundation/Bootstrap/LoadEnvironmentVariables.php', *CONSOLE_INPUT,
            *(f'vendor/vlucas/phpdotenv/src/{name}.php' for name in
              ('Dotenv', 'Store/StoreBuilder', 'Store/FileStore', 'Store/StoreInterface', 'Store/File/Paths',
               'Parser/Parser', 'Parser/ParserInterface', 'Loader/Loader', 'Loader/LoaderInterface',
               'Store/File/Reader', 'Exception/InvalidPathException', 'Exception/ExceptionInterface')),
        ], setup + r'''
            $app->beforeBootstrapping(Illuminate\Foundation\Bootstrap\LoadConfiguration::class,
                fn() => var_dump($app->configurationIsCached()));
            $app->bootstrapWith([Illuminate\Foundation\Bootstrap\LoadEnvironmentVariables::class,
                                 Illuminate\Foundation\Bootstrap\LoadConfiguration::class,
                                 Illuminate\Foundation\Bootstrap\HandleExceptions::class]);
            var_dump($app->hasBeenBootstrapped(), $app->configurationIsCached(),
                     $app->environmentFile(), $app->isBooted(), $app->environment(), date_default_timezone_get());
            try { trigger_error('bootstrap warning', E_USER_WARNING); }
            catch (ErrorException $e) { var_dump($e->getMessage(), $e->getSeverity()); }''')
        probes['Environment file'] = ([
            *probes['Environment bootstrap'][0], 'vendor/symfony/polyfill-ctype/Ctype.php',
            *(f'vendor/vlucas/phpdotenv/src/{name}.php' for name in
              ('Util/Str', 'Util/Regex', 'Parser/Lines', 'Parser/EntryParser', 'Parser/Value',
               'Parser/Entry', 'Parser/Lexer', 'Loader/Resolver')),
            'vendor/graham-campbell/result-type/src/Success.php', 'vendor/graham-campbell/result-type/src/Result.php',
        ], r'''
            $app = require __DIR__.'/bootstrap/app.php';
            $app->useEnvironmentPath($environmentPath);
            $app->bootstrapWith([Illuminate\Foundation\Bootstrap\LoadEnvironmentVariables::class]);
            var_dump(env('KIN_LABEL'), env('KIN_ENABLED'), env('KIN_NEST'));''')
        packages = 'bootstrap/cache/packages.php'
        if not (app / packages).is_file():
            parser.error(f'--kernel needs a generated {packages} to avoid rebuilding the manifest')
        probes['Facade bootstrap'] = ([
            *configuration, 'Foundation/Bootstrap/RegisterFacades.php', 'Support/Facades/Facade.php',
            'Foundation/AliasLoader.php', 'Foundation/PackageManifest.php', 'Filesystem/Filesystem.php',
            *COLLECTION, 'Support/Facades/Config.php',
        ], setup + r'''
            $app->bootstrapWith([Illuminate\Foundation\Bootstrap\LoadConfiguration::class,
                                 Illuminate\Foundation\Bootstrap\RegisterFacades::class]);
            var_dump(Illuminate\Support\Facades\Config::get('app.env'));
            Illuminate\Support\Facades\Config::set('app.env', 'local');
            var_dump(config('app.env'), $app->environment());''')
        package_providers = list(dict.fromkeys([
            *provider_boot, *configuration, 'Foundation/Bootstrap/RegisterFacades.php', 'Support/Facades/Facade.php',
            'Foundation/AliasLoader.php', 'Foundation/PackageManifest.php', 'Filesystem/Filesystem.php',
            'Foundation/ProviderRepository.php', 'Foundation/Events/LocaleUpdated.php',
            'vendor/nesbot/carbon/src/Carbon/Laravel/ServiceProvider.php',
            'vendor/nunomaduro/termwind/src/Laravel/TermwindServiceProvider.php',
        ]))
        cached_app = r'''
            $app = new Illuminate\Foundation\Application(__DIR__);
            $app->useBootstrapPath($bootstrap);'''
        probes['Package providers'] = (package_providers, cached_app + r'''
            $app->bootstrapWith([Illuminate\Foundation\Bootstrap\LoadConfiguration::class,
                                 Illuminate\Foundation\Bootstrap\RegisterFacades::class,
                                 Illuminate\Foundation\Bootstrap\RegisterProviders::class]);
            var_dump($app->isBooted(), array_keys($app->getLoadedProviders()), $app->getDeferredServices());
            $app->bootstrapWith([Illuminate\Foundation\Bootstrap\BootProviders::class]);
            var_dump($app->isBooted());''')
        component = 'Console/View/Components/Component.php'
        probes['Console templates'] = ([component, 'Console/View/Components/Line.php'], r'''
            $line = new Illuminate\Console\View\Components\Line(null);
            $compile = new ReflectionMethod($line, 'compile');
            $data = ['marginTop'=>1, 'bgColor'=>'blue', 'fgColor'=>'white', 'title'=>'info', 'content'=>'a & <b>'];
            var_dump($compile->invoke($line, 'line', $data),
                     $compile->invoke($line, 'alert', ['content'=>'different']), ob_get_level());''')
        blade_paths = [
            'View/Compilers/BladeCompiler.php', 'View/Compilers/Compiler.php', 'View/Compilers/CompilerInterface.php',
            'View/Compilers/ComponentTagCompiler.php', 'Reflection/Traits/ReflectsClosures.php',
            'Filesystem/Filesystem.php', 'Conditionable/Traits/Conditionable.php', 'Macroable/Traits/Macroable.php',
            'Support/Str.php', 'Collections/Arr.php', 'Support/Stringable.php', 'Support/Traits/Dumpable.php',
            'Support/Traits/Tappable.php',
            *(f'View/Compilers/Concerns/Compiles{trait}.php' for trait in (
                'Authorizations', 'Classes', 'Comments', 'Components', 'Conditionals', 'Contexts', 'Echos', 'Errors',
                'Fragments', 'Helpers', 'Includes', 'Injections', 'Json', 'Js', 'Layouts', 'Loops', 'RawPhp', 'Sessions',
                'Stacks', 'Styles', 'Translations', 'UseStatements')),
        ]
        compiler = r'''$compiler = new Illuminate\View\Compilers\BladeCompiler(new Illuminate\Filesystem\Filesystem, __DIR__.'/cache');'''
        probes['Blade compiler'] = (blade_paths, compiler + r'''
            foreach (['Hello, {{ $name }}!', '@if (str_contains($name, ")")) {!! $name !!} @endif',
                      '@foreach ($rows as $row){{ $row }}@endforeach', '{{-- hide --}} @verbatim {{ raw }} @endverbatim',
                      'before <?php echo "hello"; ?> after'] as $template) var_dump($compiler->compileString($template));''')
        for label, template in [('health', HEALTH), ('welcome', WELCOME)]:
            probes[f'Blade {label} source'] = (blade_paths, compiler + f'echo $compiler->compileString(file_get_contents(__DIR__."/{template}"));')
        probes['Blade health render'] = (list(dict.fromkeys([
            *blade_paths, 'View/Engines/CompilerEngine.php',
            *CONTAINER, 'Config/Repository.php', 'Macroable/Traits/Macroable.php', 'Contracts/Config/Repository.php',
            'View/Engines/PhpEngine.php', 'Contracts/View/Engine.php', 'Filesystem/Filesystem.php',
            'Conditionable/Traits/Conditionable.php', 'Collections/Arr.php', 'Support/EncodedHtmlString.php',
            'Support/HtmlString.php', 'Contracts/Support/Htmlable.php',
        ])), r'''
            Illuminate\Container\Container::getInstance()->instance('config',
                new Illuminate\Config\Repository(['app'=>['name'=>'Kin & <friends>']]));
            $engine = new Illuminate\View\Engines\CompilerEngine($compiler, $files);
            foreach ([null, 'bad'] as $error) echo $engine->get($view, ['exception'=>$error]);''')
        probes['Blade stale cache'] = ([*blade_paths, *COLLECTION], r'''
            $path = $compiler->getCompiledPath($view);
            var_dump($compiler->isExpired($view));
            $compiler->compile($view);
            var_dump($compiler->isExpired($view), filemtime($path) - filemtime($view), hash_file('xxh128', $path));''')
        probes['Blade cold cache'] = ([*blade_paths, *COLLECTION], r'''
            $path = $compiler->getCompiledPath($view);
            var_dump(file_exists($path));
            $compiler->compile($view);
            var_dump(file_exists($path), fileperms($path));
            echo file_get_contents($path);''')
        probes['Console kernel'] = (CONSOLE_KERNEL, r'''
            spl_autoload_register(function ($class) { echo $class, "\n"; }, true, true);
            $app = require __DIR__.'/bootstrap/app.php';
            $kernel = $app->make(Illuminate\Contracts\Console\Kernel::class);
            var_dump(get_class($kernel), $app->make(Illuminate\Contracts\Console\Kernel::class) === $kernel,
                     $app->isBooted());''')
        probes['HTTP kernel'] = (HTTP_KERNEL, r'''
            spl_autoload_register(function ($class) { echo $class, "\n"; }, true, true);
            $app = require __DIR__.'/bootstrap/app.php';
            $kernel = $app->make(Illuminate\Contracts\Http\Kernel::class);
            var_dump(get_class($kernel), $app->make(Illuminate\Contracts\Http\Kernel::class) === $kernel,
                     get_class($app['router']), $app->isBooted());''')
        routes = [
            *ROUTER, 'Routing/Route.php', 'Conditionable/Traits/Conditionable.php',
            'Routing/CreatesRegularExpressionRouteConstraints.php', 'Routing/FiltersControllerMiddleware.php',
            'Routing/ResolvesRouteDependencies.php', 'Routing/RouteAction.php', 'Reflection/Reflector.php',
            'Routing/RouteUri.php',
        ]
        probes['Route registration'] = ([*KERNEL_BASE, *routes], r'''
            $app = require __DIR__.'/bootstrap/app.php';
            $route = $app['router']->get('/hi/{name}', fn($name) => 'hi '.$name);
            $route->prefix('/api/');
            var_dump($route->uri(), $route->getPrefix(), $route->methods());''')
        skeleton = list(dict.fromkeys([
            *package_providers, *routes, 'Filesystem/FilesystemServiceProvider.php',
            'Foundation/Support/Providers/EventServiceProvider.php', 'Collections/LazyCollection.php',
            'Foundation/Events/DiscoverEvents.php', 'Support/Facades/Event.php', 'Support/Facades/Route.php',
            'Support/Str.php', 'Foundation/Http/HealthCheck.php', 'Routing/RouteRegistrar.php',
            'Routing/RouteFileRegistrar.php', 'Routing/RouteGroup.php',
        ]))
        boot_skeleton = r'''
            $app = require __DIR__.'/bootstrap/app.php';
            $app->useBootstrapPath($bootstrap);
            $app->bootstrapWith([Illuminate\Foundation\Bootstrap\LoadConfiguration::class,
                                 Illuminate\Foundation\Bootstrap\RegisterFacades::class,
                                 Illuminate\Foundation\Bootstrap\RegisterProviders::class,
                                 Illuminate\Foundation\Bootstrap\BootProviders::class]);'''
        probes['Skeleton routes'] = (skeleton, boot_skeleton + r'''
            var_dump($app->isBooted());
            foreach ($app['router']->getRoutes() as $route) {
                var_dump($route->uri(), $route->methods(), $route->getActionName());
            }''')
        request = [
            'Http/Request.php',
            *(f'vendor/symfony/http-foundation/{name}.php' for name in
              ('Request', 'AcceptHeader', 'AcceptHeaderItem', 'FileBag', 'ParameterBag', 'HeaderBag',
               'HeaderUtils', 'InputBag', 'ServerBag')),
            *(f'Http/Concerns/{name}.php' for name in ('CanBePrecognitive', 'InteractsWithContentTypes',
                                                      'InteractsWithFlashData', 'InteractsWithInput')),
            'Support/Traits/Dumpable.php', 'Support/Traits/InteractsWithData.php',
            'Conditionable/Traits/Conditionable.php', 'Contracts/Support/Arrayable.php',
        ]
        probes['HTTP request'] = ([*PROVIDERS, *request], r'''
            $app = require __DIR__.'/bootstrap/app.php';
            $request = Illuminate\Http\Request::create('/up?foo=bar&n=1&n=2');
            var_dump($request->getMethod(), $request->server->get('REQUEST_URI'),
                     $request->query('foo'), $request->query('n'));''')
        if args.filter:
            polyfills = ['vendor/symfony/polyfill-mbstring/Mbstring.php', 'vendor/symfony/polyfill-ctype/Ctype.php']
            models = r'''
                class Order extends Illuminate\Database\Eloquent\Model {
                    protected $table = 'orders';
                    protected $fillable = ['title', 'active', 'items'];
                    protected $casts = ['active'=>'boolean', 'items'=>'array'];
                    protected $hidden = ['private_note'];
                    public function buyer() { return $this->belongsTo(Buyer::class, 'buyer_id'); }
                }
                class Buyer extends Illuminate\Database\Eloquent\Model {
                    protected $table = 'buyers';
                    protected $fillable = ['name'];
                    public $timestamps = false;
                    public function orders() { return $this->hasMany(Order::class, 'buyer_id'); }
                }
            '''
            probes['Eloquent signed URLs'] = (polyfills.copy(), models + r'''
                $app = new Illuminate\Foundation\Application(__DIR__);
                $app->instance('config', new Illuminate\Config\Repository(['app'=>['key'=>'fixture']]));
                $app->instance('request', Illuminate\Http\Request::create('https://shop.example/'));
                $router = $app['router'];
                $router->get('/orders/{order}', fn() => 'ok')->name('order');
                $router->getRoutes()->refreshNameLookups();
                $url = $app['url'];
                $order = new Order;
                $order->id = 7;
                $params = ['z'=>'x+y', 'order'=>$order, 'a'=>'red blue'];
                foreach ([true, false] as $absolute) {
                    $link = $url->signedRoute('order', $params, null, $absolute);
                    echo $link, PHP_EOL;
                    $request = Illuminate\Http\Request::create($link);
                    var_dump($url->hasValidSignature($request, $absolute));
                    $extra = Illuminate\Http\Request::create($link.'&page=3');
                    var_dump($url->hasValidSignature($extra, $absolute), $url->hasValidSignature($extra, $absolute, ['page']));
                }
            ''')
            probes['Eloquent'] = (polyfills.copy(), models + r'''
                $sqlite = new Illuminate\Database\SQLiteConnection(null);
                $resolver = new Illuminate\Database\ConnectionResolver(['local'=>$sqlite]);
                $resolver->setDefaultConnection('local');
                Order::setConnectionResolver($resolver);
                $order = new Order(['title'=>'Desk', 'active'=>1, 'items'=>['book','lamp'], 'ignored'=>3]);
                var_dump($order->getAttributes(), $order->items, $order->active);
                $order->syncOriginal();
                $order->active = false;
                var_dump($order->getDirty(), $order->toArray(), $order->toJson());
                $rows = Order::hydrate([
                    (object)['id'=>7, 'buyer_id'=>3, 'active'=>1, 'items'=>'["lamp"]', 'private_note'=>'a'],
                    (object)['id'=>2, 'buyer_id'=>3, 'active'=>0, 'items'=>null, 'private_note'=>'b'],
                ]);
                $first = $rows->find(7);
                $first->active = true;
                var_dump($rows->modelKeys(), $first->exists, $first->isDirty(), $first->getRawOriginal('items'),
                         $first->items, $first->private_note);
                $buyers = Buyer::hydrate([['id'=>3, 'name'=>'Ada'], ['id'=>5, 'name'=>'Bo']]);
                $many = $buyers->first()->orders();
                $many->match($many->initRelation($buyers->all(), 'orders'), $rows, 'orders');
                $inverse = $first->buyer();
                $inverse->match($inverse->initRelation($rows->all(), 'buyer'), $buyers, 'buyer');
                var_dump($first->buyer === $buyers->first(), $buyers->last()->orders->count(), $buyers->toJson());
                $orders = Order::query()->where('active', true)->whereIn('id', [2,5])->orderByDesc('created_at')->limit(3);
                var_dump($orders->toSql(), $orders->getBindings());
                $emulated = ['options'=>[PDO::ATTR_EMULATE_PREPARES=>true]];
                foreach ([$sqlite, new Illuminate\Database\MySqlConnection(null),
                          new Illuminate\Database\PostgresConnection(null),
                          new Illuminate\Database\PostgresConnection(null, '', '', $emulated)] as $db) {
                    $query = $db->table('orders as o')->select('o.id','u.name as buyer')
                        ->join('users as u', 'o.user_id', '=', 'u.id')
                        ->where('o.active', true)->where(function ($q) {
                            $q->whereIn('o.id', [2,5])->orWhereNull('o.paid_at');
                        })->where('u.name', "O'Reilly")->orderByDesc('o.created_at')->limit(3)->offset(1);
                    var_dump($query->toSql(), $query->getBindings(), $db->prepareBindings($query->getBindings()));
                    var_dump($db->table('orders')->whereIn('id', [])->toSql());
                }''')
            if args.pdo_sqlite:
                database = models + r'''
                    $app = new Illuminate\Foundation\Application(__DIR__);
                    $app->instance('config', new Illuminate\Config\Repository(['database'=>[
                        'default'=>'local', 'connections'=>['local'=>['driver'=>'sqlite','database'=>':memory:']]
                    ]]));
                    $app->register(Illuminate\Database\DatabaseServiceProvider::class);
                    $app->bootstrapWith([Illuminate\Foundation\Bootstrap\BootProviders::class]);
                    $sqlite = $app['db']->connection();
                    var_dump(Order::getConnectionResolver() === $app['db'], $sqlite->getRawPdo() instanceof Closure);
                    $schema = $app['db.schema'];
                    var_dump($schema->hasTable('buyers'));
                    $schema->create('buyers', function (Illuminate\Database\Schema\Blueprint $table) {
                        $table->id();
                        $table->string('name')->unique();
                    });
                    var_dump(get_class($sqlite->getPdo()), $sqlite->getRawPdo() === $sqlite->getPdo());
                    $schema->create('orders', function (Illuminate\Database\Schema\Blueprint $table) {
                        $table->id();
                        $table->unsignedBigInteger('buyer_id')->index();
                        $table->boolean('active')->default(true);
                        $table->json('items')->nullable();
                    });
                    var_dump($schema->hasTable('buyers'), $schema->hasTable('orders'));
                    $sqlite->table('buyers')->insert([['id'=>3,'name'=>"O'Reilly"], ['id'=>5,'name'=>'Bo']]);
                    $sqlite->table('orders')->insert([
                        ['id'=>7,'buyer_id'=>3,'active'=>true,'items'=>'["lamp"]'],
                        ['id'=>2,'buyer_id'=>3,'active'=>false,'items'=>null],
                    ]);
                '''
                probes['Eloquent SQLite'] = (polyfills.copy(), database + r'''
                    $lookup = Buyer::whereRaw("'?' = '?' and name = ?", ["O'Reilly"])->where('id',3);
                    var_dump($lookup->toRawSql(), $lookup->first()->name);
                    var_dump($sqlite->escape("a\0b", true));
                    try { $sqlite->escape("a\0b"); } catch (RuntimeException $e) { echo $e->getMessage(), "\n"; }
                    var_dump(Order::where('active',true)->get()->toJson());
                    var_dump(Buyer::with('orders')->orderBy('id')->get()->toJson());
                    var_dump(Order::where('buyer_id',5)->count());
                    $new = new Order(['active'=>true, 'items'=>['ink']]);
                    $new->timestamps = false;
                    $new->buyer_id = 5;
                    var_dump($new->save(), $new->getKey(), $new->wasRecentlyCreated, $new->isDirty());
                    $new->active = false;
                    var_dump($new->save(), $new->wasChanged('active'), Order::find($new->id)->toJson());
                    var_dump($new->delete(), $new->exists, Order::find($new->id));
                ''')
                probes['Eloquent returning'] = (polyfills.copy(), database + r'''
                    $buyers = $sqlite->table('buyers');
                    $batch = [['name'=>'Jo'], ['name'=>'Ada']];
                    var_dump($buyers->insertReturning($batch, ['name','id'])->toJson());
                    var_dump($buyers->insertOrIgnoreReturning([['name'=>'Jo'], ['name'=>'Sam']], ['id','name'], 'name')->toJson());
                    var_dump($buyers->insertOrIgnoreReturning($batch)->toJson());
                    var_dump($buyers->upsert([['id'=>5,'name'=>'Bea'], ['id'=>12,'name'=>'Kai']], ['id'], ['name']));
                    var_dump($buyers->orderBy('id')->get()->toJson());
                    // Raw dumps also check handle reuse after the schema builder's collection loops.
                    var_dump($sqlite->select('select id, name from buyers where id in (?, ?) order by id', [3, 9]));
                ''')
                probes['Eloquent named bindings'] = (polyfills.copy(), r'''
                    $sqlite = new Illuminate\Database\SQLiteConnection(new PDO('sqlite::memory:'));
                    $sqlite->statement('create table buyers (id integer primary key, name text)');
                    $sqlite->insert('insert into buyers values (:id, :name), (9, :other)', ['other'=>'Sam', 'name'=>"O'Reilly", 'id'=>3]);
                    var_dump($sqlite->select("select id, name, ':buyer' as marker from buyers where id = :buyer or name = :name order by id",
                        ['name'=>"O'Reilly", 'buyer'=>9]));
                    var_dump($sqlite->update('update buyers set name = :name where id = :id and :id > 0', [':id'=>9, 'name'=>'Sam II']));
                    var_dump($sqlite->selectOne('select name from buyers where id = :id', ['id'=>9]));
                ''')
                probes['Eloquent unprepared'] = (polyfills.copy(), r'''
                    $sqlite = new Illuminate\Database\SQLiteConnection(new PDO('sqlite::memory:'));
                    var_dump($sqlite->unprepared('create table prices (id integer primary key, amount real)'));
                    $sqlite->forgetRecordModificationState();
                    var_dump($sqlite->hasModifiedRecords());
                    var_dump($sqlite->unprepared('insert into prices values (1, 3.75), (2, 0.125) returning id'));
                    var_dump($sqlite->hasModifiedRecords(), $sqlite->table('prices')->sum('amount'));
                    $sqlite->beginTransaction();
                    $sqlite->unprepared('update prices set amount = amount * 2');
                    var_dump($sqlite->table('prices')->sum('amount'));
                    $sqlite->rollBack();
                    var_dump($sqlite->getPdo()->query('select id, amount from prices order by id', PDO::FETCH_COLUMN, 1)->fetchAll());
                ''')
                probes['Eloquent JSON updates'] = (polyfills.copy(), r'''
                    $sqlite = new Illuminate\Database\SQLiteConnection(new PDO('sqlite::memory:'));
                    $sqlite->statement('create table users (id integer primary key, prefs json)');
                    $users = $sqlite->table('users');
                    $users->insert([
                        ['id'=>1, 'prefs'=>'{"mail":{"daily":true,"hour":9},"tags":[1,2,3],"note":null}'],
                        ['id'=>2, 'prefs'=>null],
                    ]);
                    var_dump((clone $users)->whereJsonContainsKey('prefs->note')->count());
                    var_dump($users->update(['prefs->mail->daily'=>false, 'prefs->tags'=>['new'], 'prefs->note'=>null]));
                    var_dump((clone $users)->orderBy('id')->pluck('prefs')->all());
                    var_dump((clone $users)->whereJsonContainsKey('prefs->note')->count());
                    var_dump((clone $users)->whereJsonLength('prefs->tags', 1)->count());
                    var_dump((clone $users)->whereJsonLength('prefs->mail->hour', 0)->pluck('id')->all());
                ''')
                probes['Eloquent string keys'] = (polyfills.copy(), database + r'''
                    class Package extends Illuminate\Database\Eloquent\Model {
                        use Illuminate\Database\Eloquent\Concerns\HasUuids;
                        protected $fillable = ['name'];
                        public $timestamps = false;
                    }
                    class Label extends Illuminate\Database\Eloquent\Model {
                        use Illuminate\Database\Eloquent\Concerns\HasUlids;
                        protected $fillable = ['name'];
                        public $timestamps = false;
                    }
                    $schema->create('packages', function ($table) { $table->uuid('id')->primary(); $table->string('name'); });
                    $schema->create('labels', function ($table) { $table->ulid('id')->primary(); $table->string('name'); });
                    foreach ([Package::class, Label::class] as $class) {
                        $first = $class::create(['name'=>'lamp']);
                        $second = $class::create(['name'=>'desk']);
                        var_dump($first->getKeyType(), $first->getIncrementing(), $first->id !== $second->id);
                        var_dump($first instanceof Package ? Illuminate\Support\Str::isUuid($first->id, 7)
                            : Illuminate\Support\Str::isUlid($first->id), $class::find($first->id)->name);
                    }
                ''')
                probes['Eloquent timestamps'] = (polyfills.copy(), database + r'''
                    class Parcel extends Illuminate\Database\Eloquent\Model {
                        use Illuminate\Database\Eloquent\SoftDeletes;
                        protected $fillable = ['name'];
                    }
                    $schema->create('parcels', function ($table) {
                        $table->id();
                        $table->string('name');
                        $table->timestamps();
                        $table->softDeletes();
                    });
                    Illuminate\Support\Carbon::setTestNow('2024-02-29 23:59:59');
                    $parcel = Parcel::create(['name'=>'lamp']);
                    var_dump($parcel->getAttributes(), $parcel->fresh()->toJson());
                    Illuminate\Support\Carbon::setTestNow('2024-03-01 00:00:01');
                    var_dump($parcel->touch(), $parcel->wasChanged('updated_at'), $parcel->fresh()->toJson());
                    var_dump($parcel->delete(), $parcel->trashed(), Parcel::find(1), Parcel::withTrashed()->count());
                    $deleted = Parcel::onlyTrashed()->firstOrFail();
                    var_dump($deleted->toJson(), $deleted->restore(), Parcel::first()->toJson());
                    var_dump($deleted->forceDelete(), Parcel::withTrashed()->count());
                ''')
                probes['Eloquent pivot'] = (polyfills.copy(), database + r'''
                    class Subscriber extends Buyer {
                        public function subscriptions() {
                            return $this->belongsToMany(Order::class, 'subscriptions', 'buyer_id', 'order_id')
                                ->withPivot('copies')->orderByPivot('copies');
                        }
                    }
                    $schema->create('subscriptions', function ($table) {
                        $table->integer('buyer_id');
                        $table->integer('order_id');
                        $table->integer('copies');
                        $table->primary(['buyer_id', 'order_id']);
                    });
                    $buyer = Subscriber::findOrFail(3);
                    $buyer->subscriptions()->attach([2=>['copies'=>4], 7=>['copies'=>1]]);
                    var_dump($buyer->subscriptions->toJson());
                    var_dump($buyer->subscriptions()->sync([2=>['copies'=>3]]));
                    var_dump($buyer->subscriptions->count(), $buyer->refresh()->subscriptions->toJson());
                    var_dump($buyer->subscriptions()->detach(), $buyer->subscriptions()->count());
                ''')
                probes['Eloquent aggregates'] = (polyfills.copy(), database + r'''
                    $buyers = Buyer::withCount('orders')->withExists('orders')
                        ->withAvg('orders', 'id')->withSum('orders', 'id')->orderBy('id')->get();
                    var_dump($buyers->toJson());
                    var_dump(Buyer::whereHas('orders', fn($query) => $query->where('active', true))->pluck('id')->all());
                    $empty = Order::where('buyer_id', 5);
                    var_dump($empty->sum('id'), $empty->avg('id'));
                ''')
                probes['Eloquent foreign keys'] = (polyfills.copy(), r'''
                    $app = new Illuminate\Foundation\Application(__DIR__);
                    $config = require __DIR__.'/config/database.php';
                    $config['connections']['sqlite']['database'] = ':memory:';
                    $config['connections']['sqlite']['url'] = null;
                    $app->instance('config', new Illuminate\Config\Repository(['database'=>$config]));
                    $app->register(Illuminate\Database\DatabaseServiceProvider::class);
                    $sqlite = $app['db']->connection('sqlite');
                    $schema = $sqlite->getSchemaBuilder();
                    $schema->create('buyers', function ($t) { $t->id(); });
                    $schema->create('orders', function ($t) {
                        $t->id();
                        $t->foreignId('buyer_id')->constrained('buyers')->cascadeOnDelete();
                    });
                    $sqlite->table('buyers')->insert(['id'=>5]);
                    $sqlite->table('orders')->insert([['buyer_id'=>5], ['buyer_id'=>5]]);
                    $sqlite->beginTransaction();
                    $schema->disableForeignKeyConstraints();
                    try { $sqlite->table('orders')->insert(['buyer_id'=>7]); }
                    catch (Illuminate\Database\QueryException $e) { var_dump($e->errorInfo); }
                    var_dump($sqlite->table('buyers')->delete(5), $sqlite->table('orders')->count());
                    $sqlite->rollBack();
                    var_dump($sqlite->table('orders')->count());
                    $schema->withoutForeignKeyConstraints(fn() => $sqlite->table('orders')->insert(['buyer_id'=>7]));
                    var_dump($sqlite->scalar('pragma foreign_keys'), $sqlite->table('buyers')->delete(5));
                    var_dump($sqlite->table('orders')->pluck('buyer_id')->all());
                ''')
                probes['Eloquent validation'] = (polyfills.copy(), database + r'''
                    $translator = new Illuminate\Translation\Translator(new Illuminate\Translation\ArrayLoader, 'en');
                    $factory = new Illuminate\Validation\Factory($translator, $app);
                    $factory->setPresenceVerifier(new Illuminate\Validation\DatabasePresenceVerifier($app['db']));
                    $buyer = Buyer::findOrFail(3);
                    $rules = [
                        'name'=>['required', Illuminate\Validation\Rule::unique('buyers', 'name')->ignore($buyer)],
                        'buyers'=>['array', Illuminate\Validation\Rule::exists('buyers', 'id')],
                        'order'=>[Illuminate\Validation\Rule::exists('orders', 'id')->where('active', 1)],
                    ];
                    foreach ([["O'Reilly", [3,5,3], 7], ['Bo', [3,9], 2], ['Jo', [], 7]] as [$name,$buyers,$order]) {
                        $validator = $factory->make(compact('name','buyers','order'), $rules);
                        $valid = $validator->passes();
                        var_dump($valid, $validator->errors()->toArray());
                        if ($valid) var_dump($validator->validated());
                    }
                    $sqlite->table('orders')->where('id', 7)->update(['items'=>'{"sku":42,"note":null}']);
                    $query = Order::where('items->sku', '42');
                    var_dump($query->toSql(), $query->count(), Order::where('items->sku', 42)->count());
                    var_dump(Order::whereJsonContainsKey('items->note')->count(), Order::whereJsonContainsKey('items->missing')->count());
                    $rules = ['sku'=>[Illuminate\Validation\Rule::exists('orders', 'items->sku')]];
                    foreach (['42', '042', 42, 43] as $sku) {
                        var_dump($factory->make(['sku'=>$sku], $rules)->passes());
                    }
                ''')
                probes['Eloquent transactions'] = (polyfills.copy(), database + r'''
                    $sqlite->transaction(function ($db) {
                        $db->afterCommit(fn() => print "outer committed\n");
                        $db->table('orders')->insert(['buyer_id'=>5]);
                        try {
                            $db->transaction(function ($nested) {
                                $nested->afterCommit(fn() => print "inner committed\n");
                                $nested->table('orders')->insert(['buyer_id'=>5]);
                                throw new RuntimeException('cancel nested insert');
                            });
                        } catch (RuntimeException $e) {
                            var_dump($e->getMessage(), $db->transactionLevel(), $db->getPdo()->lastInsertId());
                        }
                        var_dump($db->getPdo()->inTransaction(), Order::where('buyer_id',5)->get()->toJson());
                    });
                    $sqlite->beginTransaction();
                    $sqlite->table('orders')->delete();
                    var_dump(Order::count());
                    $sqlite->rollBack();
                    var_dump($sqlite->getPdo()->inTransaction(), Order::count());
                ''')
                probes['Eloquent constraints'] = (polyfills.copy(), database + r'''
                    foreach (['Bo', null] as $name) {
                        try {
                            $sqlite->transaction(function ($db) use ($name) {
                                $db->table('buyers')->insert(['name'=>'Temporary']);
                                $db->table('buyers')->insert(['name'=>$name]);
                            });
                        } catch (Illuminate\Database\QueryException $e) {
                            var_dump(get_class($e), $e->getCode(), $e->getMessage(), $e->errorInfo,
                                $e->getBindings(), $e->columns ?? null, get_class($e->getPrevious()),
                                $e->getPrevious()->getCode(), $sqlite->transactionLevel(), Buyer::count());
                        }
                    }
                    $sqlite->transaction(function () {
                        foreach (['Temporary', 'Bo', 'Temporary'] as $name) {
                            $buyer = Buyer::createOrFirst(['name'=>$name]);
                            var_dump($buyer->getKey(), $buyer->wasRecentlyCreated);
                        }
                    });
                    var_dump(Buyer::count());
                ''')
                probes['Eloquent cursor'] = (polyfills.copy(), database + r'''
                    $orders = Order::orderBy('id')->cursor();
                    $sqlite->table('orders')->insert(['buyer_id'=>5]);
                    foreach ($orders as $key => $order) {
                        var_dump($key, $order->getKey(), $order->active, $order->items);
                        if ($key === 1) break;
                    }
                    var_dump($orders->pluck('id')->all());
                    foreach ($sqlite->table('buyers')->orderByDesc('id')->cursor() as $buyer) {
                        var_dump($buyer->id, $buyer->name);
                    }
                ''')
                probes['Eloquent pagination'] = (polyfills.copy(), database + r'''
                    $sqlite->table('orders')->insert([['buyer_id'=>5],['buyer_id'=>3],['buyer_id'=>5]]);
                    $query = fn() => Order::orderBy('buyer_id')->orderByDesc('id');
                    $page = $query()->paginate(2, ['*'], 'p', 2);
                    var_dump($page->total(), $page->lastPage(), $page->pluck('id')->all(), $page->nextPageUrl());
                    $first = $query()->cursorPaginate(2);
                    $next = $first->nextCursor()->encode();
                    $sqlite->table('orders')->where('id',9)->delete();
                    $second = $query()->cursorPaginate(2, ['*'], 'cursor', $next);
                    $back = $query()->cursorPaginate(2, ['*'], 'cursor', $second->previousCursor()->encode());
                    foreach ([$first,$second,$back] as $batch) {
                        var_dump($batch->pluck('id')->all(), $batch->previousPageUrl(), $batch->nextPageUrl());
                    }
                ''')
                probes['Eloquent database cache'] = (polyfills.copy(), database + r'''
                    Illuminate\Support\Facades\Facade::setFacadeApplication($app);
                    $migration = require __DIR__.'/database/migrations/0001_01_01_000001_create_cache_table.php';
                    $migration->up();
                    $store = new Illuminate\Cache\DatabaseStore($sqlite, 'cache', 'demo:', 'cache_locks', []);
                    $cache = new Illuminate\Cache\Repository($store);
                    var_dump($cache->put('cart', ['id'=>7], 3600), $cache->add('cart', [], 3600), $cache->pull('cart'));
                    $limiter = new Illuminate\Cache\RateLimiter($cache);
                    foreach ([1,2,3] as $i) {
                        var_dump($limiter->attempt('order', 2, fn() => $i, 3600));
                    }
                    $limiter->clear('order');
                    var_dump($limiter->attempt('order', 2, fn() => null, 3600));
                    $a = $store->lock('order', 3600, 'a');
                    $b = $store->lock('order', 3600, 'b');
                    var_dump($a->get(), $b->get(), $b->release(), $a->release(), $b->get(), $b->release());
                ''')
                jobs = database + r'''
                    Illuminate\Support\Facades\Facade::setFacadeApplication($app);
                    $migration = require __DIR__.'/database/migrations/0001_01_01_000002_create_jobs_table.php';
                    $migration->up();
                    $queue = new Illuminate\Queue\DatabaseQueue($sqlite, 'jobs', 'orders', 3600);
                    $queue->setContainer($app);
                '''
                probes['Eloquent database queue'] = (polyfills.copy(), jobs + r'''
                    foreach ([PDO::ATTR_DRIVER_NAME, PDO::ATTR_SERVER_VERSION, PDO::ATTR_CLIENT_VERSION] as $attr) {
                        var_dump($sqlite->getPdo()->getAttribute($attr));
                    }
                    class ProcessOrder {
                        public function handle($job, $data) {
                            var_dump($job->attempts(), Order::findOrFail($data['id'])->items);
                            if ($job->attempts() === 1) $job->release(0);
                            else $job->delete();
                        }
                    }
                    $payload = json_encode(['job'=>'ProcessOrder@handle','data'=>['id'=>7]]);
                    var_dump($queue->pushRaw($payload), $queue->pushRaw($payload, 'other'));
                    $job = $queue->pop();
                    var_dump($queue->reservedSize(), $queue->pop());
                    $job->fire();
                    var_dump($job->isReleased(), $queue->pendingSize(), $queue->reservedSize());
                    $retry = $queue->pop();
                    var_dump($retry->getJobId(), $retry->getRawBody() === $payload);
                    $retry->fire();
                    var_dump($retry->isDeleted(), $queue->size(), $queue->size('other'));
                ''')
                probes['Eloquent queued model'] = (polyfills.copy(), jobs + r'''
                    $app->register(Illuminate\Bus\BusServiceProvider::class);
                    class ShipOrder implements Illuminate\Contracts\Queue\ShouldQueue {
                        use Illuminate\Queue\SerializesModels;
                        public function __construct(public Order $order) {}
                        public function handle() { var_dump($this->order->getKey(), $this->order->items); }
                    }
                    $order = Order::findOrFail(7);
                    var_dump($queue->push(new ShipOrder($order)));
                    $sqlite->table('orders')->where('id', 7)->update(['items'=>json_encode(['chair'])]);
                    var_dump($order->items);
                    $job = $queue->pop();
                    var_dump($job->resolveName(), $job->attempts());
                    $job->fire();
                    var_dump($job->isDeleted(), $queue->size());
                ''')
                probes['Eloquent migrations'] = (polyfills.copy(), database + r'''
                    Illuminate\Support\Facades\Facade::setFacadeApplication($app);
                    $repository = new Illuminate\Database\Migrations\DatabaseMigrationRepository($app['db'], 'migrations');
                    $repository->createRepository();
                    $migrator = new Illuminate\Database\Migrations\Migrator($repository, $app['db'], new Illuminate\Filesystem\Filesystem);
                    $folder = __DIR__.'/database/migrations';
                    var_dump(array_map('basename', $migrator->run($folder)), $repository->getRan());
                    var_dump($repository->getLastBatchNumber(), $migrator->run($folder));
                    $tables = ['users', 'password_reset_tokens', 'sessions', 'cache', 'cache_locks', 'jobs', 'job_batches', 'failed_jobs'];
                    foreach ($tables as $table) var_dump($schema->hasTable($table));
                    var_dump(array_map('basename', $migrator->rollback([$folder])), $repository->getRan());
                    foreach ($tables as $table) var_dump($schema->hasTable($table));
                    var_dump(array_map('basename', $migrator->run($folder)), $repository->getRan());
                ''')
                users = database + r'''
                    Illuminate\Support\Facades\Facade::setFacadeApplication($app);
                    $migration = require __DIR__.'/database/migrations/0001_01_01_000000_create_users_table.php';
                    $migration->up();
                '''
                probes['Eloquent credentials'] = (polyfills.copy(), users + r'''
                    Illuminate\Support\Carbon::setTestNow('2024-02-29 23:59:59');
                    $app->register(Illuminate\Hashing\HashServiceProvider::class);
                    $user = App\Models\User::create([
                        'name'=>'Ada', 'email'=>'ada@example.test', 'password'=>'fixture',
                        'id'=>5, 'email_verified_at'=>'2020-01-01',
                    ])->fresh();
                    $hasher = new Illuminate\Hashing\BcryptHasher(['verify'=>true]);
                    $hash = $user->password;
                    var_dump($hasher->info($hash), $hasher->needsRehash($hash), $hasher->needsRehash($hash, ['rounds'=>11]));
                    var_dump($user->toJson(), $hasher->check('fixture', $hash), $user->hasVerifiedEmail());
                    $user->password = $hash;
                    var_dump($user->isDirty('password'), $user->markEmailAsVerified(), $user->fresh()->toJson());
                    $provider = new Illuminate\Auth\EloquentUserProvider($hasher, App\Models\User::class);
                    $handler = new Illuminate\Session\DatabaseSessionHandler($sqlite, 'sessions', 60);
                    $store = new Illuminate\Session\Store('kin', $handler);
                    $store->start();
                    $guard = new Illuminate\Auth\SessionGuard('web', $provider, $store);
                    $id = $store->getId();
                    foreach (['incorrect', 'fixture'] as $value) {
                        var_dump($guard->attempt(['email'=>'ada@example.test', 'password'=>$value]),
                            $guard->id(), $store->getId() !== $id);
                    }
                ''')
                probes['Eloquent protected route'] = (polyfills.copy(), users + r'''
                    $sqlite->table('users')->insert(['id'=>5, 'name'=>'Ada', 'email'=>'ada@example.test', 'password'=>'unused']);
                    $app['config']->set('auth', [
                        'defaults'=>['guard'=>'web'],
                        'guards'=>['web'=>['driver'=>'session', 'provider'=>'users']],
                        'providers'=>['users'=>['driver'=>'eloquent', 'model'=>App\Models\User::class]],
                    ]);
                    $app->instance('hash', new Illuminate\Hashing\BcryptHasher);
                    $app->instance('cookie', new Illuminate\Cookie\CookieJar);
                    $handler = new Illuminate\Session\DatabaseSessionHandler($sqlite, 'sessions', 60);
                    $app->instance('session.store', new Illuminate\Session\Store('kin', $handler));
                    $app['session.store']->start();
                    $app->register(Illuminate\Auth\AuthServiceProvider::class);
                    $app['config']->set('view.paths', []);
                    $app->register(Illuminate\Filesystem\FilesystemServiceProvider::class);
                    $app->register(Illuminate\View\ViewServiceProvider::class);
                    $app->singleton(Illuminate\Contracts\Debug\ExceptionHandler::class, Illuminate\Foundation\Exceptions\Handler::class);
                    $gate = $app->make(Illuminate\Contracts\Auth\Access\Gate::class);
                    $gate->define('edit-order', fn($user, $owner) => $user->id === $owner);
                    $cache = new Illuminate\Cache\Repository(new Illuminate\Cache\ArrayStore);
                    $app->instance(Illuminate\Cache\RateLimiter::class, new Illuminate\Cache\RateLimiter($cache));
                    $router = $app['router'];
                    $kernel = new Illuminate\Foundation\Http\Kernel($app, $router);
                    $router->get('/account/{owner}', function (Illuminate\Http\Request $request, $owner) use ($gate) {
                        $gate->authorize('edit-order', (int)$owner);
                        return ['name'=>$request->user()->name];
                    })->middleware([Illuminate\Auth\Middleware\Authenticate::class, Illuminate\Routing\Middleware\ThrottleRequests::class.':2,10']);
                    foreach (['guest'=>5, 'login'=>5, 'forbidden'=>6, 'limited'=>5, 'logout'=>5] as $step=>$owner) {
                        $request = Illuminate\Http\Request::create('/account/'.$owner, 'GET', [], [], [], ['HTTP_ACCEPT'=>'application/json']);
                        if ($step === 'login') $app['auth']->guard()->loginUsingId(5);
                        if ($step === 'logout') $app['auth']->guard()->logout();
                        $response = $kernel->handle($request);
                        $kernel->terminate($request, $response);
                        var_dump($response->getStatusCode(), $response->headers->get('Content-Type'), $response->getContent());
                        var_dump($response->headers->get('X-RateLimit-Remaining'), $response->headers->has('Retry-After'));
                    }
                ''')
                probes['Eloquent session guard'] = (polyfills.copy(), users + r'''
                    $sqlite->table('users')->insert(['id'=>5, 'name'=>'Ada', 'email'=>'ada@example.test', 'password'=>'unused']);
                    $provider = new Illuminate\Auth\EloquentUserProvider(new Illuminate\Hashing\BcryptHasher, App\Models\User::class);
                    $id = str_repeat('x', 40);
                    for ($i = 0; $i < 3; $i++) {
                        $handler = new Illuminate\Session\DatabaseSessionHandler($sqlite, 'sessions', 60);
                        $store = new Illuminate\Session\Store('kin', $handler, $id);
                        $store->start();
                        $guard = new Illuminate\Auth\SessionGuard('web', $provider, $store);
                        $guard->setCookieJar(new Illuminate\Cookie\CookieJar);
                        var_dump($guard->id());
                        if ($i === 0) {
                            $token = $store->token();
                            var_dump($guard->loginUsingId(42), $guard->loginUsingId(5)->name);
                            var_dump($id !== $store->getId(), $token !== $store->token());
                        } elseif ($i === 1) {
                            var_dump($guard->user()->toArray());
                            $guard->logout();
                            var_dump($guard->guest());
                        }
                        $id = $store->getId();
                        $store->save();
                    }
                ''')
                probes['Eloquent database sessions'] = (polyfills.copy(), users + r'''
                    $handler = new Illuminate\Session\DatabaseSessionHandler($sqlite, 'sessions', 60);
                    var_dump($handler->validateId('a'), $handler->read('a'));
                    var_dump($handler->write('a', "one\0two"), $handler->read('a'));
                    $handler->write('a', 'updated');
                    var_dump($sqlite->table('sessions')->value('payload'), $handler->read('a'));
                    $sqlite->table('sessions')->update(['last_activity'=>1]);
                    var_dump($handler->validateId('a'), $handler->read('a'));
                    var_dump($handler->gc(3600), $handler->validateId('a'));
                    $id = str_repeat('a', 40);
                    for ($i = 0; $i < 3; $i++) {
                        $handler = new Illuminate\Session\DatabaseSessionHandler($sqlite, 'sessions', 60);
                        $store = new Illuminate\Session\Store('kin', $handler, $id);
                        $store->start();
                        if ($i === 0) {
                            $store->put('order', 7);
                            $store->flash('notice', 'saved');
                            $token = $store->token();
                        } else {
                            var_dump($store->get('order'), $store->get('notice'), $store->token() === $token);
                        }
                        if ($i === 1) {
                            $store->migrate(true);
                            var_dump($handler->validateId($id), $store->getId() !== $id);
                            $id = $store->getId();
                        }
                        $store->save();
                    }
                    var_dump($sqlite->table('sessions')->count());
                ''')
                probes['Eloquent routes'] = (polyfills.copy(), database + r'''
                    $router = $app['router'];
                    $kernel = new Illuminate\Foundation\Http\Kernel($app, $router);
                    $router->get('/orders/{order}', fn(Order $order) => $order->load('buyer'))
                        ->middleware(Illuminate\Routing\Middleware\SubstituteBindings::class)
                        ->missing(fn() => new Illuminate\Http\JsonResponse(['error'=>'missing'],404));
                    foreach ([7,42,2] as $id) {
                        $request = Illuminate\Http\Request::create('/orders/'.$id);
                        $response = $kernel->handle($request);
                        $kernel->terminate($request, $response);
                        var_dump($app['request'] === $request, $kernel->requestStartedAt());
                        var_dump($response->getStatusCode(), $response->headers->get('Content-Type'), $response->getContent());
                    }
                ''')
            probes['Request capture'] = ([*request, 'Macroable/Traits/Macroable.php', 'Support/Str.php',
                                          'vendor/symfony/polyfill-mbstring/Mbstring.php'], r'''
                $_SERVER = ['REQUEST_METHOD' => 'POST', 'REQUEST_URI' => '/orders/42?item=book',
                            'HTTP_HOST' => 'shop.example', 'HTTP_X_ORDER' => 'abc', 'HTTPS' => 'on'];
                $_GET = ['item' => 'book'];
                $_POST = ['_method' => 'PATCH', 'item' => 'pen'];
                $_COOKIE = ['cart' => '42'];
                $request = Illuminate\Http\Request::capture();
                var_dump($request->getRealMethod(), $request->getMethod(), $request->path(),
                         $request->getSchemeAndHttpHost(), $request->header('X-Order'), $request->cookie('cart'),
                         $request->query('item'), $request->input('item'));
                $_SERVER['CONTENT_TYPE'] = 'application/x-www-form-urlencoded';
                foreach (['PUT', 'PATCH', 'DELETE', 'QUERY'] as $method) {
                    $_SERVER['REQUEST_METHOD'] = $method;
                    $_POST = ['item'=>'from '.$method];
                    $request = Illuminate\Http\Request::capture();
                    var_dump($request->getMethod(), $request->query('item'), $request->input('item'));
                }''')
            probes['JSON request'] = ([*probes['Request capture'][0], 'Collections/Arr.php',
                                       'vendor/symfony/http-foundation/Exception/JsonException.php',
                                       'vendor/symfony/http-foundation/Exception/UnexpectedValueException.php',
                                       'vendor/symfony/http-foundation/Exception/RequestExceptionInterface.php'], r'''
                $_SERVER = ['REQUEST_METHOD'=>'POST', 'CONTENT_TYPE'=>'application/json'];
                $captured = Illuminate\Http\Request::capture();
                var_dump($captured->getContent(), $captured->json()->all());
                foreach (['{"id":3,"items":[{"qty":2}],"large":9223372036854775808}', '{bad', ''] as $body) {
                    $base = Symfony\Component\HttpFoundation\Request::create('/orders?id=7', 'POST', [], [], [],
                        ['CONTENT_TYPE'=>'application/problem+json'], $body);
                    $request = Illuminate\Http\Request::createFromBase($base);
                    var_dump($request->isJson(), $request->input('id'), $request->json('items.0.qty'),
                             $request->json('large'), stream_get_contents($request->getContent(true)));
                    try { var_dump($base->toArray()); }
                    catch (Throwable $e) { var_dump(get_class($e), $e->getMessage()); }
                }''')
            preloads['Console request'] = PRELOAD
            probes['Console request'] = ([
                *configuration, 'Foundation/Bootstrap/SetRequestForConsole.php', *request,
            ], setup + r'''
                $app->bootstrapWith([Illuminate\Foundation\Bootstrap\LoadConfiguration::class,
                                     Illuminate\Foundation\Bootstrap\SetRequestForConsole::class]);
                var_dump($app['request']->getUri(), $app['request']->getMethod(), $app['request']->path());''')
            probes['Validated input'] = ([
                *PROVIDERS, *request, 'vendor/symfony/http-foundation/Exception/BadRequestException.php',
                'vendor/symfony/http-foundation/Exception/UnexpectedValueException.php',
                'vendor/symfony/http-foundation/Exception/RequestExceptionInterface.php',
            ], r'''
                $app = require __DIR__.'/bootstrap/app.php';
                $request = Illuminate\Http\Request::create('/users/42?n=2&flag=yes&bad=02');
                var_dump($request->path(), $request->query->getInt('n'), $request->query->getBoolean('flag'));
                try { $request->query->getInt('bad'); }
                catch (Throwable $e) { var_dump(get_class($e), $e->getMessage()); }''')
        response = [
            'Http/Response.php', 'Http/ResponseTrait.php',
            *(f'vendor/symfony/http-foundation/{name}.php' for name in
              ('Response', 'ResponseHeaderBag', 'HeaderBag')),
        ]
        probes['HTTP response'] = ([*PROVIDERS, *response], r'''
            $app = require __DIR__.'/bootstrap/app.php';
            $response = new Illuminate\Http\Response('hello', 201, ['X-Kin' => 'ok']);
            var_dump($response->getContent(), $response->getStatusCode(), $response->headers->get('x-kin'));''')
        if args.filter:
            standalone = [
                *CONTAINER, 'Collections/Arr.php', 'Macroable/Traits/Macroable.php',
                'Contracts/Container/ContextualAttribute.php', *DISPATCHER,
                *routes, *request, *response, *COLLECTION,
                'Routing/CallableDispatcher.php', 'Routing/Contracts/CallableDispatcher.php',
                'Routing/Events/Routing.php', 'Routing/Events/RouteMatched.php', 'Routing/RouteParameterBinder.php',
                *(f'vendor/symfony/routing/{name}.php' for name in
                  ('Route', 'RouteCompiler', 'RouteCompilerInterface', 'CompiledRoute')),
                *(f'Routing/Matching/{name}.php' for name in
                  ('UriValidator', 'ValidatorInterface', 'MethodValidator', 'SchemeValidator', 'HostValidator')),
                'Routing/SortedMiddleware.php', 'Routing/Pipeline.php', 'Pipeline/Pipeline.php',
                'Contracts/Pipeline/Pipeline.php', 'Routing/Events/PreparingResponse.php', 'Routing/Events/ResponsePrepared.php',
                'Routing/MiddlewareNameResolver.php', 'Contracts/Support/Responsable.php',
                'Http/JsonResponse.php', 'vendor/symfony/http-foundation/JsonResponse.php',
                *(f'vendor/symfony/http-kernel/Exception/{name}.php' for name in
                  ('HttpException', 'HttpExceptionInterface', 'NotFoundHttpException', 'MethodNotAllowedHttpException')),
            ]
            application = list(dict.fromkeys(provider_boot + standalone))
            health = list(dict.fromkeys([
                *skeleton, *standalone, 'View/ViewServiceProvider.php', 'Foundation/Events/DiagnosingHealth.php',
                'Routing/Attributes/Controllers/Middleware.php', 'Routing/Attributes/Controllers/WithoutMiddleware.php',
                'Routing/ControllerDispatcher.php', 'Routing/Contracts/ControllerDispatcher.php',
                'Routing/ResponseFactory.php', 'Contracts/Routing/ResponseFactory.php', 'Routing/Redirector.php',
                'Routing/UrlGenerator.php', 'Contracts/Routing/UrlGenerator.php', 'View/Engines/EngineResolver.php',
                'View/FileViewFinder.php', 'View/ViewFinderInterface.php', 'View/Factory.php', 'Contracts/View/Factory.php',
                *(f'View/Concerns/Manages{name}.php' for name in
                  ('Components', 'Events', 'Fragments', 'Layouts', 'Loops', 'Stacks', 'Translations')),
                'vendor/symfony/polyfill-mbstring/Mbstring.php',
            ]))
            probes['Skeleton health'] = (health, boot_skeleton + r'''
                $request = Illuminate\Http\Request::create('/up', 'GET', [], [], [], ['HTTP_ACCEPT'=>'application/json']);
                $app->instance('request', $request);
                $response = $app['router']->dispatch($request);
                var_dump($response->getStatusCode(), $response->headers->get('Content-Type'), $response->getContent());''')
            route_setup = r'''
                $router = $app['router'];
                $router->get('/hi/{name}', fn($name) => 'hello '.$name);'''
            probes['Application dispatch'] = ([
                *application, 'Routing/ControllerDispatcher.php', 'Routing/Contracts/ControllerDispatcher.php',
                'Routing/Attributes/Controllers/Middleware.php', 'Routing/Attributes/Controllers/WithoutMiddleware.php',
                'Support/Str.php', 'vendor/symfony/polyfill-mbstring/Mbstring.php',
            ], r'''
                $app = new Illuminate\Foundation\Application(__DIR__);
                $app->bootstrapWith([Illuminate\Foundation\Bootstrap\BootProviders::class]);
            ''' + route_setup + r'''
                var_dump($app->isBooted(), $router === $app['router']);
                foreach (['Jo%20Li', 'Ada'] as $name) {
                    $request = Illuminate\Http\Request::create('/hi/'.$name);
                    $response = $router->dispatch($request);
                    var_dump($response->getStatusCode(), $response->getContent());
                }
                class OrderService { public function label($id) { return 'order:'.$id; } }
                class OrderController {
                    public function __construct(private OrderService $orders) {}
                    public function store(Illuminate\Http\Request $request, int $id) {
                        return ['label'=>$this->orders->label($id), 'qty'=>$request->input('qty')];
                    }
                }
                $router->post('/orders/{id}', [OrderController::class, 'store']);
                foreach ([[42, '{"qty":3}'], [17, '{}']] as [$id, $body]) {
                    $request = Illuminate\Http\Request::create('/orders/'.$id.'?qty=1', 'POST', [], [], [],
                        ['CONTENT_TYPE'=>'application/json'], $body);
                    $app->instance('request', $request);
                    $response = $router->dispatch($request);
                    var_dump($response->getStatusCode(), $response->getContent());
                }''')
            # Supply dependencies before their importing traits to reduce compiler
            # passes. Composer still decides when each declaration becomes visible.
            carbon_classes = [
                *(f'Traits/{trait}' for trait in (
                    'Boundaries', 'Comparison', 'ToStringFormat', 'Converter', 'ObjectInitialisation',
                    'LocalFactory', 'Creator', 'Difference', 'Eras', 'Mixin', 'Macro', 'MagicParameter',
                    'Modifiers', 'Cast', 'Mutability', 'StaticOptions', 'StaticLocalization', 'Localization',
                    'Options', 'IntervalRounding', 'Rounding', 'Serialization', 'Test', 'Timestamp',
                    'Units', 'Week', 'Date', 'IntervalStep')),
                'Constants/DiffOptions', 'Constants/Format', 'Constants/TranslationOptions', 'Constants/UnitValue',
                'CarbonInterface', 'Carbon', 'CarbonTimeZone', 'CarbonConverterInterface', 'CarbonInterval',
                'Factory', 'FactoryImmutable', 'CarbonImmutable',
            ]
            kernel = list(dict.fromkeys([
                *application, *package_providers, 'Foundation/Http/Kernel.php', 'Contracts/Http/Kernel.php', 'Support/Carbon.php',
                *(f'{carbon}{name}.php' for name in carbon_classes),
                'vendor/symfony/clock/ClockInterface.php', 'vendor/psr/clock/src/ClockInterface.php',
                'Support/Facades/Request.php', 'Foundation/Http/Events/RequestHandled.php', 'Foundation/Events/Terminating.php',
                'Support/Str.php', 'Foundation/Bootstrap/LoadEnvironmentVariables.php', 'Foundation/Bootstrap/HandleExceptions.php',
            ]))
            probes['Kernel handle'] = (kernel, cached_app + route_setup + r'''
                $before = $app->isBooted();
                $app->terminating(function() { echo "app terminated\n"; });
                class StampRequest {
                    function handle($request, $next) {
                        $response = $next($request);
                        $response->headers->set('X-Method', $request->getMethod());
                        return $response;
                    }
                    function terminate($request, $response) {
                        var_dump($request->path(), $response->headers->get('X-Method'));
                        var_dump($response->getStatusCode(), $response->getContent());
                    }
                }
                $app->singleton(Illuminate\Contracts\Http\Kernel::class, Illuminate\Foundation\Http\Kernel::class);
                $kernel = $app->make(Illuminate\Contracts\Http\Kernel::class);
                $kernel->pushMiddleware(StampRequest::class);
                $app->terminating(function() use ($kernel) { var_dump(get_class($kernel->requestStartedAt())); });
                $_SERVER = ['REQUEST_METHOD' => 'GET', 'REQUEST_URI' => '/hi/Jo%20Li', 'HTTP_HOST' => 'kin.example'];
                $request = Illuminate\Http\Request::capture();
                $app->handleRequest($request);
                var_dump($before, $app->isBooted());
                var_dump($app['request'] === $request, headers_sent(), http_response_code(), $kernel->requestStartedAt());''')
            front_paths = list(dict.fromkeys([
                *health, *HTTP_KERNEL, *kernel,
                'Http/Middleware/ValidatePathEncoding.php', 'Foundation/Http/Middleware/InvokeDeferredCallbacks.php',
                'Http/Middleware/TrustProxies.php', 'Http/Middleware/HandleCors.php', 'vendor/fruitcake/php-cors/src/CorsService.php',
                'Http/Middleware/ValidatePostSize.php', 'Foundation/Http/Middleware/TrimStrings.php',
                'Foundation/Http/Middleware/TransformsRequest.php', 'Foundation/Http/Middleware/ConvertEmptyStringsToNull.php',
                'Support/Defer/DeferredCallbackCollection.php', 'View/Component.php',
            ]))
            request_setup = r'''
                $_SERVER = ['REQUEST_METHOD'=>'%s', 'REQUEST_URI'=>'%s', 'HTTP_HOST'=>'kin.example',
                            'HTTP_ACCEPT'=>'%s',
                            'APP_CONFIG_CACHE'=>$bootstrap.'/cache/config.php',
                            'APP_SERVICES_CACHE'=>$bootstrap.'/cache/services.php',
                            'APP_PACKAGES_CACHE'=>$bootstrap.'/cache/packages.php',
                            'APP_EVENTS_CACHE'=>$bootstrap.'/cache/events.php',
                            'APP_ROUTES_CACHE'=>$bootstrap.'/cache/routes-v7.php'];
                $_GET = ['name'=>'  Kin ', 'empty'=>'  ', 'password'=>'  keep  '];'''
            dispatch = r'''
                require __DIR__.'/public/index.php';
                var_dump(http_response_code(), $app->isBooted(), is_float(LARAVEL_START),
                         $app->getCachedServicesPath() === $_SERVER['APP_SERVICES_CACHE'], $app['request']->query());'''
            front_code = request_setup + dispatch
            probes['Front controller'] = (front_paths, front_code % ('GET', '/up', 'application/json'))
            probes['Router dispatch'] = (list(dict.fromkeys(standalone)), r'''
                $app = new Illuminate\Container\Container;
                $events = new Illuminate\Events\Dispatcher($app);
                $router = new Illuminate\Routing\Router($events, $app);
                $app->instance(Illuminate\Routing\Contracts\CallableDispatcher::class,
                               new Illuminate\Routing\CallableDispatcher($app));
                class Stamp {
                    function handle($request, $next) {
                        $response = $next($request);
                        $response->headers->set('X-Kin', $request->getMethod());
                        return $response;
                    }
                }
                $router->get('/hi/{name}', fn($name) => 'hello '.$name)->middleware(Stamp::class);
                $router->get('/json/{name}', fn($name) => ['hello' => $name]);
                foreach ([['GET','/hi/Kin'], ['HEAD','/hi/Kin'], ['GET','/json/Ada'],
                          ['GET','/missing'], ['POST','/hi/Kin'], ['GET','/hi/Jo%20Li?x=7']] as [$method,$uri]) {
                    try {
                        $response = $router->dispatch(Illuminate\Http\Request::create($uri, $method));
                        var_dump($response->getStatusCode(), $response->getContent(),
                                 $response->headers->get('Content-Type'), $response->headers->get('X-Kin'));
                    } catch (Symfony\Component\HttpKernel\Exception\HttpException $e) {
                        var_dump(get_class($e), $e->getStatusCode(), $e->getMessage(), $e->getHeaders());
                    }
                }''')
    if args.artisan:
        probes = {'artisan --version': ([], ['--version']),
                  'artisan list --format=json --short': ([], ['list', '--format=json', '--short']),
                  'artisan route:list --json': ([], ['route:list', '--json']),
                  'artisan help migrate --format=json': ([], ['help', 'migrate', '--format=json']),
                  'artisan config:show hashing.bcrypt': ([], ['config:show', 'hashing.bcrypt']),
                  'artisan env': ([], ['env'])}
    elif args.defaults:
        probes = {'Package discovery': ([*package_providers, *COLLECTION, 'Collections/Arr.php'], r'''
            $packages = new Illuminate\Foundation\PackageManifest(new Illuminate\Filesystem\Filesystem, __DIR__, $path);
            $packages->build();
            echo file_get_contents($path);''')}
        for method, uri in [('GET', '/up'), ('HEAD', '/up'), ('POST', '/up'), ('GET', '/missing')]:
            probes[f'{method} {uri}'] = (front_paths, front_code % (method, uri, 'application/json'))
        probes['Uncached GET /up'] = ([*front_paths, 'vendor/symfony/polyfill-ctype/Ctype.php'], front_code % ('GET', '/up', 'application/json'))
        cold_dispatch = r'''
            $_SERVER['APP_SERVICES_CACHE'] = $services;
            if (file_exists($services)) throw new Exception('Expected an empty service cache');''' + dispatch + r'''
            echo file_get_contents($services), PHP_EOL;'''
        probes['Cold services GET /up'] = (front_paths, request_setup % ('GET', '/up', 'application/json') + cold_dispatch)
        # index.php defines LARAVEL_START, which adds elapsed time to the HTML.
        # Enter the application directly so neither side needs output rewriting.
        html = request_setup + r'''
            require __DIR__.'/vendor/autoload.php';
            $app = require __DIR__.'/bootstrap/app.php';
            $app->handleRequest(Illuminate\Http\Request::capture());
            var_dump(http_response_code(), $app->isBooted(), defined('LARAVEL_START'),
                     $app->getCachedServicesPath() === $_SERVER['APP_SERVICES_CACHE'], $app['request']->query());'''
        probes['HTML GET /up'] = (front_paths, html % ('GET', '/up', 'text/html'))
        probes['Stale HTML GET /up'] = probes['HTML GET /up']
        # Have the reference framework issue one cookie. Both requests receive
        # the same bytes, including the random IV. A second name must not work.
        cookie = subprocess.check_output(php + ['-r', r'''
            require __DIR__.'/vendor/autoload.php';
            $key = str_repeat('x', 32);
            $prefix = Illuminate\Cookie\CookieValuePrefix::create('cart', $key);
            echo (new Illuminate\Encryption\Encrypter($key, 'aes-256-cbc'))->encryptString($prefix.'basket');
        '''], cwd=app, env={}).decode('ascii')
        if not re.fullmatch(r'[A-Za-z0-9+/]+=*', cookie):
            raise SystemExit('Expected a Base64 Laravel cookie')
        incoming = f"$_COOKIE = ['cart'=>'{cookie}', 'other'=>'{cookie}', 'invalid'=>'invalid'];\n"
        probes['Blade cold welcome'] = ([*blade_paths, *COLLECTION], r'''
            $compiler->compile($view);
            echo file_get_contents($compiler->getCompiledPath($view));''')
        home_setup = incoming + request_setup % ('GET', '/', 'text/html')
        cookies = r'''var_dump($app['request']->cookie('cart'), $app['request']->cookie('other'), $app['request']->cookie('invalid'));'''
        probes['HTML GET /'] = (front_paths, home_setup + dispatch + cookies)
        # CLI headers_list() is empty. Inspect Symfony’s response object and
        # compare each random cookie with the session that produced it.
        probes['Response cookies'] = ([*front_paths, 'vendor/symfony/polyfill-ctype/Ctype.php'], home_setup + r'''
            require __DIR__.'/vendor/autoload.php';
            $app = require __DIR__.'/bootstrap/app.php';
            $kernel = $app->make(Illuminate\Contracts\Http\Kernel::class);
            $request = Illuminate\Http\Request::capture();
            $response = $kernel->handle($request);
            $session = $request->session();
            $expected = ['XSRF-TOKEN'=>$session->token(), $session->getName()=>$session->getId()];
            $cipher = $app['encrypter'];
            $jar = [];
            $response->send();
            foreach ($response->headers->getCookies() as $cookie) {
                $name = $cookie->getName();
                $jar[$name] = $cookie->getValue();
                $plain = $cipher->decryptString($cookie->getValue());
                $value = Illuminate\Cookie\CookieValuePrefix::validate($name, $plain, [$cipher->getKey()]);
                if (!isset($expected[$name]) || $value !== $expected[$name] || strlen($value) !== 40) {
                    throw new Exception('Unexpected response cookie');
                }
                unset($expected[$name]);
                var_dump($name, $cookie->getPath(), $cookie->getDomain(), $cookie->isSecure(),
                         $cookie->isHttpOnly(), $cookie->getSameSite(), $cookie->isPartitioned());
            }
            if ($expected || $response->getStatusCode() !== 200) throw new Exception('Incomplete response');
            $kernel->terminate($request, $response);
            ''' + cookies + r'''
            $id = $session->getId();
            $token = $session->token();
            foreach ([true, false] as $valid) {
                $session->flush();
                $session->setId(null);
                if ($session->getId() === $id || $session->token() !== null) throw new Exception('Session still populated');
                $_COOKIE = $jar;
                if (!$valid) $_COOKIE[$session->getName()] = substr($jar[$session->getName()], 8);
                $_GET = ['page'=>$valid ? '  second ' : '  third '];
                $next = Illuminate\Http\Request::capture();
                $reply = $kernel->handle($next);
                if (($next->session()->getId() === $id) !== $valid || ($next->session()->token() === $token) !== $valid) {
                    throw new Exception('Unexpected session recovery');
                }
                var_dump($reply->getStatusCode(), $next->query(), $next->cookie('cart'),
                         $next->cookie('XSRF-TOKEN') === $token, $reply->getContent() === $response->getContent());
                $kernel->terminate($next, $reply);
            }''')
        probes['Form submission'] = (probes['Response cookies'][0], request_setup % ('GET', '/form', 'application/json') + r'''
            require __DIR__.'/vendor/autoload.php';
            $app = require __DIR__.'/bootstrap/app.php';
            $kernel = $app->make(Illuminate\Contracts\Http\Kernel::class);
            $kernel->bootstrap();
            $app['router']->get('/form', function () { return ['ready'=>true]; })->middleware('web');
            $app['router']->post('/form', function (Illuminate\Http\Request $request) {
                $fields = $request->validate(['title'=>'required|string']);
                return ['saved'=>$fields['title']];
            })->middleware('web');
            $first = Illuminate\Http\Request::capture();
            $response = $kernel->handle($first);
            if ($response->getStatusCode() !== 200) throw new Exception('Form did not load');
            $_COOKIE = [];
            foreach ($response->headers->getCookies() as $cookie) $_COOKIE[$cookie->getName()] = $cookie->getValue();
            $kernel->terminate($first, $response);
            $_SERVER['REQUEST_METHOD'] = 'POST';
            foreach ([200, 419, 422] as $status) {
                $first->session()->flush();
                $first->session()->setId(null);
                $_POST = ['title'=>$status === 422 ? '  ' : '  Kin  '];
                $_SERVER['HTTP_X_XSRF_TOKEN'] = $status === 419 ? 'invalid' : $_COOKIE['XSRF-TOKEN'];
                $request = Illuminate\Http\Request::capture();
                $reply = $kernel->handle($request);
                if ($reply->getStatusCode() !== $status) throw new Exception('Unexpected form status');
                var_dump($reply->getStatusCode(), $reply->getContent());
                $kernel->terminate($request, $reply);
            }''')
        probes['Uncached HTML GET /'] = (probes['Uncached GET /up'][0], r'''
            $_ENV = ['SESSION_DRIVER'=>'array', 'CACHE_STORE'=>'array', 'LOG_CHANNEL'=>'stderr',
                     'APP_KEY'=>str_repeat('x', 32), 'VIEW_COMPILED_PATH'=>$bootstrap.'/views'];
            ''' + home_setup + cold_dispatch + cookies)
        probes['Welcome view'] = (front_paths, request_setup % ('GET', '/', 'text/html') + r'''
            require __DIR__.'/vendor/autoload.php';
            $app = require __DIR__.'/bootstrap/app.php';
            $app->instance('request', Illuminate\Http\Request::capture());
            $app->make(Illuminate\Contracts\Http\Kernel::class)->bootstrap();
            echo view('welcome')->render(), PHP_EOL;''')
    classmap = (app / 'vendor/composer/autoload_classmap.php').read_text()
    mapped = {'vendor' + suffix for suffix in re.findall(r"\$vendorDir \. '(/[^']+)'", classmap)}
    failures = 0
    compiled_view = None
    compiled_welcome = None
    discovered = None
    for name, (paths, probe) in probes.items():
        eloquent = name.startswith('Eloquent')
        sqlite_probe = eloquent and name not in ('Eloquent', 'Eloquent signed URLs')
        discovery = name == 'Package discovery'
        cold_services = name in ('Cold services GET /up', 'Uncached HTML GET /')
        stale_request = name == 'Stale HTML GET /up'
        home = name in ('HTML GET /', 'Uncached HTML GET /', 'Response cookies')
        session = home or name == 'Form submission'
        welcome = home or name == 'Welcome view'
        html_request = stale_request or name == 'HTML GET /up' or welcome
        template = WELCOME if welcome or name in ('Blade welcome source', 'Blade cold welcome') else HEALTH
        cold = name in ('Blade cold cache', 'Blade cold welcome')
        tokenize = cold or stale_request or name in ('Blade compiler', 'Blade health source', 'Blade welcome source', 'Blade stale cache')
        front = (args.defaults and not cold and not discovery) or name == 'Front controller'
        manifest = units.copy()
        if name == 'Eloquent foreign keys':
            manifest['config/database.php'] = None
        if name == 'Eloquent database cache':
            manifest['database/migrations/0001_01_01_000001_create_cache_table.php'] = None
        if name in ('Eloquent database queue', 'Eloquent queued model'):
            manifest['database/migrations/0001_01_01_000002_create_jobs_table.php'] = None
        user_model = name in ('Eloquent session guard', 'Eloquent credentials', 'Eloquent protected route')
        database_session = name == 'Eloquent database sessions' or user_model
        if database_session:
            manifest['database/migrations/0001_01_01_000000_create_users_table.php'] = None
        if user_model:
            manifest['app/Models/User.php'] = LOADER
        ordering = []
        uncached = name in ('Uncached configuration', 'Uncached GET /up', 'Uncached HTML GET /')
        directories = ['config', 'vendor/laravel/framework/config'] if uncached else []
        if name in ('Config directory', 'Finder iterator', 'Config discovery'):
            directories = ['config']
        if name == 'Eloquent migrations':
            directories = ['database/migrations']
        directory_files = {}
        for folder in directories:
            loader = None
            if uncached:
                loader = ILLUMINATE + 'Foundation/Bootstrap/LoadConfiguration.php'
            elif name == 'Eloquent migrations':
                loader = ILLUMINATE + 'Filesystem/Filesystem.php'
            entries = directory_entries(folder)
            for entry in entries:
                if entry in ('.', '..'):
                    continue
                path = app / folder / entry
                if path.is_symlink() or not path.is_file() or path.suffix != '.php':
                    parser.error(f'use a flat {folder} directory containing only regular PHP files')
                directory_files[f'{folder}/{entry}'] = loader
            ordering.extend(['--directory-order', folder, ','.join(entries)])
        if name == 'Finder file':
            manifest['config/app.php'] = None
        if front:
            if any((app / 'storage/framework' / file).exists() for file in ('maintenance.php', 'down')):
                parser.error('use a fixture outside maintenance mode')
            manifest['public/index.php'] = None
        code = '' if front else '$loader=require __DIR__."/vendor/autoload.php";\n'
        for path in paths:
            file = path if path.startswith('vendor/') else ILLUMINATE + path
            if path in preloads.get(name, ()):
                manifest[file] = None
                code += f'require __DIR__."/{file}";\n'
            else:
                manifest[file] = LOADER
        if name == 'Console templates':
            for view in ('alert', 'line'):
                manifest[ILLUMINATE + f'Console/resources/views/components/{view}.php'] = ILLUMINATE + component
        generated = {}
        health_probe = front or name == 'Skeleton health'
        skeleton_probe = health_probe or name == 'Skeleton routes' or args.artisan
        if skeleton_probe or name in ('Package providers', 'Kernel handle'):
            # Laravel rewrites services.php when the configured provider list
            # changes. Keep every cache private, including the trace run.
            with ExitStack() as stack:
                root = Path(stack.enter_context(TemporaryDirectory(dir=app)))
                if cold_services:
                    services = Path(stack.enter_context(TemporaryDirectory(dir=app))) / 'services.php'
                    code += f'$services = __DIR__."/{services.relative_to(app)}";'
                    ordering.extend(['--scratch-directory', services.parent.name, mask])
                cache = root / 'cache'
                cache.mkdir()
                config = f'{root.name}/cache/config.php'
                package_bytes = (app / packages).read_bytes()
                if args.defaults:
                    if not discovered or discovered != package_bytes:
                        raise SystemExit('Cannot load an unverified package manifest')
                    package_bytes = discovered
                (cache / 'packages.php').write_bytes(package_bytes)
                if html_request:
                    views_dir = root / 'views'
                    views_dir.mkdir()
                if default_providers and not uncached:
                    env = {f'APP_{key}_CACHE': str(cache / file) for key, file in [
                        ('CONFIG', 'config.php'), ('PACKAGES', 'packages.php'), ('SERVICES', 'services.php'),
                        ('ROUTES', 'routes-v7.php'), ('EVENTS', 'events.php')]}
                    if html_request:
                        env['VIEW_COMPILED_PATH'] = str(views_dir)
                    if session:
                        # Only the isolated cache sees this disposable application key.
                        env.update(SESSION_DRIVER='array', CACHE_STORE='array', LOG_CHANNEL='stderr', APP_KEY='x' * 32)
                    subprocess.run(php + ['artisan', 'config:cache'], cwd=app, env=env,
                                   capture_output=True, timeout=30, check=True)
                    generated[config] = (app / config).read_bytes()
                if args.defaults:
                    probe += 'var_dump($app->configurationIsCached(), array_keys($app->getLoadedProviders()));'
                elif not args.artisan:
                    providers = r'Illuminate\Filesystem\FilesystemServiceProvider::class' if skeleton_probe else ''
                    view = ''
                    if health_probe:
                        providers += r',Illuminate\View\ViewServiceProvider::class'
                        view = "'view'=>['paths'=>[]],"
                    generated[config] = f"<?php return [{view}'app'=>['env'=>'testing','timezone'=>'UTC','providers'=>[{providers}]]];".encode()
                    (app / config).write_bytes(generated[config])
                # Trace only the warm-up. The compared request has no tracing code.
                if args.artisan:
                    # Artisan exits rather than returning to the caller.
                    trace = root / 'trace.php'
                    trace.write_text('<?php register_shutdown_function(function(){echo PHP_EOL,json_encode(get_included_files());});')
                    invocation = ['artisan', *probe]
                    warmup = ['-d', f'auto_prepend_file={trace}', *invocation]
                    manifest['bootstrap/app.php'] = None
                else:
                    env = {}
                    code += f'$bootstrap = __DIR__."/{root.name}";\n' + probe
                    invocation = ['-r', code]
                    warmup = ['-r', code + ('echo json_encode(get_included_files());' if args.defaults else '')]
                warm = subprocess.run(php + warmup, cwd=app, env=env, capture_output=True, timeout=30, check=True)
                if default_providers:
                    for filename in json.loads(warm.stdout.splitlines()[-1]):
                        file = str(Path(filename).relative_to(app))
                        if file.startswith(('vendor/', 'app/')):
                            manifest.setdefault(file, LOADER)
                    manifest['vendor/symfony/translation/Resources/data/parents.php'] = None
                    if name == 'Form submission':
                        manifest[ILLUMINATE + 'Translation/lang/en/validation.php'] = ILLUMINATE + 'Filesystem/Filesystem.php'
                # The cache loaders must precede their candidates in the manifest.
                if not uncached:
                    manifest[config] = ILLUMINATE + 'Foundation/Bootstrap/LoadConfiguration.php'
                for file in ('packages.php', 'services.php'):
                    if cold_services and file == 'services.php':
                        services.unlink()  # Discard the trace run’s manifest before the reference request.
                        continue
                    path = f'{root.name}/cache/{file}'
                    generated[path] = (cache / file).read_bytes()
                    manifest[path] = ILLUMINATE + 'Filesystem/Filesystem.php'
                if html_request:
                    view, = views_dir.glob('*.php')
                    path = str(view.relative_to(app))
                    if home:
                        if not compiled_welcome or compiled_welcome != view.read_bytes():
                            raise SystemExit('Cannot dispatch with an unverified welcome view')
                        generated[path] = compiled_welcome
                    else:
                        generated[path] = view.read_bytes()
                    manifest[path] = ILLUMINATE + 'Filesystem/Filesystem.php'
                    modified = view_times(app, template, path, expired=stale_request)
                    if stale_request:
                        code += f'var_dump(filemtime(__DIR__."/{path}") - filemtime(__DIR__."/{template}"));'
                        invocation = ['-r', code]
                reference = subprocess.run(php + invocation, cwd=app, env=env, capture_output=True, timeout=30, check=True)
                if cold_services and b'<?php return array' not in reference.stdout:
                    raise SystemExit('Expected Laravel to build a missing service manifest')
                if name == 'Form submission' and not all(part in reference.stdout for part in (
                        b'{"saved":"Kin"}', b'CSRF token mismatch.', b'The title field is required.')):
                    raise SystemExit('Expected the trimmed title, CSRF rejection and translated validation error')
                if stale_request and not reference.stdout.endswith(b'int(1)\n'):
                    raise SystemExit('Expected the request to refresh the stale view')
                if welcome and not reference.stdout.startswith(b'<!DOCTYPE html>'):
                    raise SystemExit('Expected the Laravel welcome page')
                if home and b'string(6) "basket"\nNULL\nNULL\n' not in reference.stdout:
                    raise SystemExit('Expected only the correctly named cookie to survive middleware')
                if html_request and not welcome and (b'Application up' not in reference.stdout or b'Response rendered in' in reference.stdout):
                    raise SystemExit('Expected the untimed Laravel HTML health view')
                if args.defaults:
                    # FileViewFinder resolves each directory even for JSON.
                    # Supply a real child to establish each directory.
                    if not welcome:
                        manifest[WELCOME] = None
                    views = {
                        'laravel-exceptions': 'Foundation/Exceptions/views/404.blade.php',
                        'laravel-exceptions-renderer': 'Foundation/resources/exceptions/renderer/components/section-container.blade.php',
                        'notifications': 'Notifications/resources/views/email.blade.php',
                        'pagination': 'Pagination/resources/views/simple-bootstrap-3.blade.php',
                    }
                    for child in views.values():
                        manifest[ILLUMINATE + child] = None
                if default_providers:
                    lazy = 'vendor/nesbot/carbon/lazy/Carbon/'
                    for kind in ('Protected', 'Unprotected'):
                        manifest[lazy + kind + 'DatePeriod.php'] = None
                    for stem in ('Translator', 'MessageFormatter/MessageFormatterMapper'):
                        for kind in ('Strong', 'Weak'):
                            manifest[lazy + stem + kind + 'Type.php'] = carbon + stem + '.php'
                    manifest[carbon + 'Lang/en.php'] = carbon + 'AbstractTranslator.php'
        elif discovery:
            with TemporaryDirectory(dir=app) as directory:
                code += f'$path = __DIR__."/{Path(directory).name}/packages.php";' + probe
                ordering.extend(['--scratch-directory', Path(directory).name, mask])
                reference = subprocess.run(php + ['-r', code], cwd=app, env={}, capture_output=True, timeout=30, check=True)
        elif cold or name in ('Blade health render', 'Blade stale cache'):
            if not cold and compiled_view is None:
                raise SystemExit('Cannot render an unverified Blade compilation')
            with TemporaryDirectory(dir=app) as directory:
                code += f'$view = __DIR__."/{template}"; $cache = __DIR__."/{Path(directory).name}";'
                code += r'''$files = new Illuminate\Filesystem\Filesystem;
                    $compiler = new Illuminate\View\Compilers\BladeCompiler($files, $cache, __DIR__);'''
                key = subprocess.check_output(php + ['-r', code + 'echo basename($compiler->getCompiledPath($view));'],
                                              cwd=app, env={}, timeout=30).decode()
                if not re.fullmatch(r'[0-9a-f]{32}\.php', key):
                    raise SystemExit('Unexpected Blade cache filename')
                path = f'{Path(directory).name}/{key}'
                expired = name == 'Blade stale cache'
                if cold:
                    ordering.extend(['--scratch-directory', Path(directory).name, mask])
                else:
                    if expired:
                        # compile() adds a path comment that compileString() omits.
                        subprocess.run(php + ['-r', code + '$compiler->compile($view);'], cwd=app, env={},
                                       capture_output=True, timeout=30, check=True)
                    else:
                        (app / path).write_bytes(compiled_view)
                    modified = view_times(app, HEALTH, path, expired=expired)
                    generated[path] = (app / path).read_bytes()
                    manifest[path] = ILLUMINATE + 'Filesystem/Filesystem.php'
                code += probe
                reference = subprocess.run(php + ['-r', code], cwd=app, env={}, capture_output=True, timeout=30, check=True)
                if expired and not reference.stdout.startswith(b'bool(true)\nbool(false)\nint(1)\n'):
                    raise SystemExit('Expected Laravel to refresh the unchanged cache by one second')
        elif name == 'Environment file':
            # Keep synthetic settings separate from the application's own .env.
            with TemporaryDirectory(dir=app) as directory:
                root = Path(directory)
                path = f'{root.name}/.env'
                generated[path] = b'\xef\xbb\xbfKIN_LABEL="Kin Test"\nKIN_ENABLED=true\nKIN_NEST="${KIN_LABEL}!"\n'
                (root / '.env').write_bytes(generated[path])
                manifest[path] = None
                code += f'$environmentPath = __DIR__."/{root.name}";\n' + probe
                reference = subprocess.run(php + ['-r', code], cwd=app, env={}, capture_output=True, timeout=30, check=True)
        else:
            code += probe
            cli = php
            if eloquent:
                if sqlite_probe:
                    cli = php + ['-d', f'extension={args.pdo_sqlite.resolve(strict=True)}']
                trace = subprocess.check_output(cli + ['-r', code + 'echo json_encode(get_included_files());'], cwd=app, env={}, timeout=30)
                for filename in json.loads(trace.splitlines()[-1]):
                    file = str(Path(filename).relative_to(app))
                    if file.startswith('vendor/') and file not in manifest:
                        manifest[file] = LOADER
                        paths.append(file.removeprefix(ILLUMINATE))
            reference = subprocess.run(cli + ['-r', code], cwd=app, env={}, capture_output=True, timeout=30, check=True)
        source = (app / 'artisan').read_bytes() if args.artisan else ('<?php ' + code).encode()
        mode = '--application-bundle' if generated or uncached or tokenize or discovery or eloquent or name == 'Application dispatch' else '--bundle'
        command = [str(Path('php_blood').resolve()), '--php', mode, str(len(source))]
        config_show = name == 'artisan config:show hashing.bcrypt'
        if config_show:
            command.append('--mbstring')
        if args.filter:
            command.append('--filter')
        if default_providers and not cold and not discovery:
            command.append('--iconv')
            if session:
                command.append('--openssl')
            command.extend(['--session-interfaces', '--pdo-constants'])
        elif eloquent:
            command.append('--iconv')
            if database_session:
                command.append('--session-interfaces')
            command.append('--pdo-sqlite' if sqlite_probe else '--pdo-constants')
        elif name == 'Environment file':
            command.append('--iconv')
        if tokenize:
            command.append('--tokenizer')
        if name == 'artisan env' or config_show:
            command.append('--dom-html')
            view = 'two-column-detail' if config_show else 'line'
            manifest[ILLUMINATE + f'Console/resources/views/components/{view}.php'] = ILLUMINATE + component
        if args.artisan:
            command.append('--register-args')
            for key, value in env.items():
                command.extend(['--env', key, value])
            manifest['routes/console.php'] = ILLUMINATE + 'Foundation/Console/Kernel.php'
            manifest['vendor/laravel/tinker/config/tinker.php'] = None
            manifest['package.json'] = None
            manifest['vendor/symfony/polyfill-ctype/Ctype.php'] = LOADER
            manifest['vendor/symfony/polyfill-mbstring/Mbstring.php'] = LOADER
        if front or 'bootstrap/app.php' in probe:
            manifest.update(dict.fromkeys(['bootstrap/app.php', 'routes/console.php']))
        if skeleton_probe:
            manifest['routes/web.php'] = ILLUMINATE + 'Routing/RouteFileRegistrar.php'
        if name == 'Facade bootstrap':
            manifest[packages] = ILLUMINATE + 'Filesystem/Filesystem.php'
        manifest.update(directory_files)
        if uncached:
            manifest['storage/framework/views/.gitignore'] = None
            if front:
                manifest['bootstrap/providers.php'] = ILLUMINATE + 'Foundation/Bootstrap/RegisterProviders.php'
        if front or args.artisan or uncached or eloquent or name in ('Request capture', 'JSON request', 'Application dispatch', 'Kernel handle'):
            prefix = 'vendor/symfony/polyfill-mbstring/'
            manifest[prefix + 'Resources/unidata/lowerCase.php'] = prefix + 'Mbstring.php'
            if default_providers or eloquent:
                manifest[prefix + 'Resources/unidata/upperCase.php'] = prefix + 'Mbstring.php'
            if name == 'artisan env':
                manifest[prefix + 'Resources/unidata/eastAsianWidthRegexp.php'] = prefix + 'Mbstring.php'
            if args.defaults or eloquent:
                for table in ('titleCaseRegexp', 'titleCase'):
                    manifest[prefix + f'Resources/unidata/{table}.php'] = prefix + 'Mbstring.php'
        for path, loader in manifest.items():
            body = generated[path] if path in generated else (app / path).read_bytes()
            command.extend(['--loader-unit', loader] if loader else ['--source-unit'])
            command.extend([path, str(len(body))])
            source += body
        # Composer tries multiple directories for Illuminate\Support. Only
        # declare a failed lookup when the fixture proves the file is absent.
        missing = ['.laravel', 'resources/lang'] if 'Foundation/Application.php' in paths else []
        if args.artisan:
            missing.extend(['.laravel', 'resources/lang', 'app/Console/Commands', 'bun.lock', 'bun.lockb',
                            'pnpm-lock.yaml', 'package-lock.json', 'yarn.lock'])
        if uncached or name in ('Environment bootstrap', 'Environment file'):
            missing.extend(absent)
        if uncached and front:
            missing.append(config)
        if front:
            missing.extend(['storage/framework/maintenance.php', 'storage/framework/down'])
        if args.defaults and front:
            missing.extend('resources/views/vendor/' + namespace for namespace in views)
        if name == 'Eloquent protected route':
            missing.append('bootstrap/cache/routes-v7.php')
        if name == 'Form submission':
            missing.extend([ILLUMINATE + 'Translation/lang/en.json', 'lang/en.json', 'lang/en/validation.php'])
        if welcome:
            missing.extend(['public/hot', 'public/build/manifest.json', 'public/build/fonts-manifest.json'])
        if skeleton_probe:
            missing.extend(['app/Listeners', f'{root.name}/cache/events.php', f'{root.name}/cache/routes-v7.php'])
        if paths == CONSOLE_KERNEL:
            missing.append('app/Console/Commands')
        for path in paths:
            if ILLUMINATE + path in mapped or not path.startswith(('Collections/', 'Support/', 'Reflection/', 'Conditionable/')):
                continue
            directory, suffix = path.split('/', 1)
            for prefix in ('Macroable', 'Collections', 'Conditionable', 'Reflection'):
                if prefix == directory:
                    break
                missing.append(f'{ILLUMINATE}{prefix}/{suffix}')
        for path in missing:
            if not (app / path).exists():
                command.extend(['--missing-unit', path])
        if html_request or name in ('Blade health render', 'Blade stale cache'):
            for file, seconds in modified.items():
                ordering[:0] = ['--mtime', file, str(seconds)]
        assets = ['composer.json', 'vendor/composer/installed.json'] if discovery else []
        if cold or html_request or name in ('Blade health source', 'Blade welcome source', 'Blade health render', 'Blade stale cache'):
            assets.append(template)
        metadata = []
        for file in assets:
            body = (app / file).read_bytes()
            metadata.extend(['--asset', file, str(len(body))])
            source += body
        ordering[:0] = metadata
        if args.artisan:
            ordering[:0] = ['--script-name', 'artisan']
            folder = 'vendor/symfony/console/Resources'
            for file in sorted((app / folder).rglob('*')):
                if file.is_symlink():
                    parser.error('use a console resource directory without symlinks')
                if file.is_file():
                    body = file.read_bytes()
                    ordering.extend(['--asset', str(file.relative_to(app)), str(len(body))])
                    source += body
            ordering.extend(['--directory-order', folder, ','.join(directory_entries(folder)), '--', *probe])
        timeout = 600 if args.artisan or html_request or session or (uncached and front) else 240 if health_probe or uncached or eloquent or name == 'Kernel handle' else 60
        filename = app / ('artisan' if args.artisan else 'probe.php')
        actual = subprocess.run(command + ['--source-name', str(filename), *ordering], cwd=app if args.artisan else None,
                                input=source, capture_output=True, timeout=timeout)
        if (actual.returncode, actual.stdout, actual.stderr) != (0, reference.stdout, reference.stderr):
            if uncached or template == WELCOME or (args.artisan and probe[0] == 'list'):
                # Avoid dumping configuration values, command catalogs or entire welcome pages.
                print(f'FAIL {name}: PHP {len(reference.stdout)} bytes; Kin exit {actual.returncode}, {len(actual.stdout)} bytes')
            else:
                print(f'FAIL {name}: PHP {reference.stdout!r} {reference.stderr!r}; Kin {actual.returncode} {actual.stdout!r} {actual.stderr!r}')
            failures += 1
        else:
            if name == 'Blade health source':
                compiled_view = actual.stdout
            if name == 'Blade cold welcome':
                compiled_welcome = actual.stdout
            if discovery:
                discovered = actual.stdout
            print(f'PASS {name}')
    return failures != 0


if __name__ == '__main__':
    raise SystemExit(main())
