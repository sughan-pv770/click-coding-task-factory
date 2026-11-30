import pytest
import click
from click.shell_completion import CompletionItem, ShellComplete
from click.testing import CliRunner


def test_onion_order_and_return_transformation():
    events = []

    def mw1(ctx, call_next):
        events.append("mw1:before")
        rv = call_next()
        events.append(f"mw1:after:{rv}")
        return f"[{rv}]"

    def mw2(ctx, call_next):
        events.append("mw2:before")
        rv = call_next()
        events.append(f"mw2:after:{rv}")
        return f"({rv})"

    @click.command(middleware=[mw1])
    def cmd():
        events.append("cmd")
        return "ok"

    cmd.add_middleware(mw2)
    rv = cmd.main([], standalone_mode=False)
    assert rv == "[(ok)]"
    assert events == ["mw1:before", "mw2:before", "cmd", "mw2:after:ok", "mw1:after:(ok)"]


def test_add_middleware_works_as_decorator_and_validates_callable():
    calls = []

    @click.command()
    def cmd():
        return 10

    @cmd.add_middleware
    def double(ctx, call_next):
        calls.append(ctx.command.name)
        return call_next() * 2

    assert callable(double)
    assert double.__name__ == "double"

    def passthrough(ctx, call_next):
        return call_next()

    assert cmd.add_middleware(passthrough) is passthrough

    assert cmd.main([], standalone_mode=False) == 20
    assert calls == ["cmd"]

    with pytest.raises(TypeError):
        click.Command("bad", middleware=["not-callable"])
    with pytest.raises(TypeError):
        cmd.add_middleware(123)
    with pytest.raises(TypeError):
        click.Command("bad2", completion_filter="not-callable")


def test_middleware_short_circuit_skips_inner_and_callback():
    ran = []

    def guard(ctx, call_next):
        ran.append("guard")
        return "blocked"

    def inner(ctx, call_next):
        ran.append("inner")
        return call_next()

    @click.command(middleware=[guard, inner])
    def secret():
        ran.append("secret")
        return "allowed"

    assert secret.main([], standalone_mode=False) == "blocked"
    assert ran == ["guard"]


def test_middleware_exception_interception_and_call_on_close_lifo():
    log = []

    def catch_mw(ctx, call_next):
        assert click.get_current_context() is ctx
        ctx.call_on_close(lambda: log.append("close:mw"))
        try:
            return call_next()
        except RuntimeError as exc:
            log.append(f"caught:{exc}")
            return "recovered"

    @click.command(middleware=[catch_mw])
    @click.pass_context
    def boom(ctx):
        ctx.call_on_close(lambda: log.append("close:cmd"))
        raise RuntimeError("kaboom")

    assert boom.main([], standalone_mode=False) == "recovered"
    assert log == ["caught:kaboom", "close:cmd", "close:mw"]


def test_uncaught_exception_runs_call_on_close_once():
    log = []

    def pass_mw(ctx, call_next):
        ctx.call_on_close(lambda: log.append("close:mw"))
        return call_next()

    @click.command(middleware=[pass_mw])
    @click.pass_context
    def fail_cmd(ctx):
        ctx.call_on_close(lambda: log.append("close:cmd"))
        raise ValueError("fatal")

    with pytest.raises(ValueError, match="fatal"):
        fail_cmd.main([], standalone_mode=False)
    assert log == ["close:cmd", "close:mw"]


def test_nested_group_inheritance_and_no_double_execution():
    log = []

    def root_mw(ctx, call_next):
        log.append(f"root_mw:{ctx.command.name}:{ctx.parent.parent.obj}")
        return call_next()

    def sub_mw(ctx, call_next):
        log.append(f"sub_mw:{ctx.command.name}")
        return call_next()

    def leaf_mw(ctx, call_next):
        log.append(f"leaf_mw:{ctx.command.name}")
        return f"leaf:{call_next()}"

    @click.group(middleware=[root_mw])
    @click.pass_context
    def root(ctx):
        ctx.obj = "ROOT_OBJ"
        log.append("root_cb")

    @root.group(middleware=[sub_mw])
    def sub():
        log.append("sub_cb")

    @sub.command(middleware=[leaf_mw])
    def leaf():
        log.append("leaf_cb")
        return "done"

    rv = root.main(["sub", "leaf"], standalone_mode=False)
    assert rv == "leaf:done"
    assert log == [
        "root_cb",
        "sub_cb",
        "root_mw:leaf:ROOT_OBJ",
        "sub_mw:leaf",
        "leaf_mw:leaf",
        "leaf_cb",
    ]


def test_inherit_middleware_false_stops_at_leaf_or_intermediate_group():
    log = []

    def root_mw(ctx, call_next):
        log.append("root")
        return call_next()

    def mid_mw(ctx, call_next):
        log.append("mid")
        return call_next()

    def leaf_mw(ctx, call_next):
        log.append("leaf")
        return call_next()

    @click.group(middleware=[root_mw])
    def root():
        pass

    @root.group(middleware=[mid_mw], inherit_middleware=False)
    def mid():
        pass

    @mid.command(middleware=[leaf_mw])
    def inherited_from_mid():
        return "from-mid"

    @mid.command(middleware=[leaf_mw], inherit_middleware=False)
    def isolated():
        return "isolated"

    assert root.main(["mid", "inherited-from-mid"], standalone_mode=False) == "from-mid"
    assert log == ["mid", "leaf"]

    log.clear()
    assert root.main(["mid", "isolated"], standalone_mode=False) == "isolated"
    assert log == ["leaf"]


def test_group_invoke_without_command_and_result_callback():
    log = []

    def g_mw(ctx, call_next):
        log.append("g_mw")
        return f"mw({call_next()})"

    @click.group(invoke_without_command=True, middleware=[g_mw])
    def cli():
        log.append("cli_cb")
        return "base"

    @cli.result_callback()
    def proc(result):
        log.append(f"res:{result}")
        return f"final:{result}"

    assert cli.main([], standalone_mode=False) == "final:mw(base)"
    assert log == ["g_mw", "cli_cb", "res:mw(base)"]


def test_chain_mode_respects_per_subcommand_inheritance_and_transforms_result_callback():
    log = []

    def chain_mw(ctx, call_next):
        log.append(f"chain_mw:{ctx.command.name}")
        return call_next() * 10

    @click.group(chain=True, middleware=[chain_mw])
    def cli():
        log.append("cli_cb")

    @cli.command()
    def a():
        return 2

    @cli.command(inherit_middleware=False)
    def b():
        return 3

    @cli.result_callback()
    def combine(results):
        return sum(results)

    rv = cli.main(["a", "b"], standalone_mode=False)
    assert rv == 23
    assert log == ["cli_cb", "chain_mw:a"]


def test_command_collection_runs_collection_source_and_command_middleware():
    log = []

    def col_mw(ctx, call_next):
        log.append("col")
        return call_next()

    def src_mw(ctx, call_next):
        log.append("src")
        return call_next()

    def cmd_mw(ctx, call_next):
        log.append("cmd")
        return call_next()

    @click.group(middleware=[src_mw])
    def src1():
        pass

    @src1.command(middleware=[cmd_mw])
    def deploy():
        return "deployed"

    @click.group(middleware=[src_mw], inherit_middleware=False)
    def src_isolated():
        pass

    @src_isolated.command(middleware=[cmd_mw])
    def audit():
        return "audited"

    col = click.CommandCollection(sources=[src1, src_isolated], middleware=[col_mw])

    assert col.main(["deploy"], standalone_mode=False) == "deployed"
    assert log == ["col", "src", "cmd"]

    log.clear()
    assert col.main(["audit"], standalone_mode=False) == "audited"
    assert log == ["src", "cmd"]


def test_ctx_invoke_and_forward_run_only_target_middleware_no_double_parent():
    log = []

    def group_mw(ctx, call_next):
        log.append(f"group:{ctx.command.name}")
        return call_next()

    def target_mw(ctx, call_next):
        log.append(f"target:{ctx.params['x']}")
        return call_next() + 1

    @click.group(middleware=[group_mw])
    def cli():
        pass

    @cli.command(middleware=[target_mw])
    @click.option("--x", type=int, default=5)
    def target(x):
        log.append(f"target_cb:{x}")
        return x * 2

    @cli.command()
    @click.option("--x", type=int, default=7)
    @click.pass_context
    def caller(ctx, x):
        log.append("caller_cb")
        return ctx.forward(target)

    rv = cli.main(["caller", "--x", "4"], standalone_mode=False)
    assert rv == 9
    assert log == ["group:caller", "caller_cb", "target:4", "target_cb:4"]


def test_shell_completion_never_executes_normal_middleware():
    mw_called = []

    def side_effect_mw(ctx, call_next):
        mw_called.append(True)
        return call_next()

    @click.group(middleware=[side_effect_mw])
    def cli():
        pass

    @cli.command(middleware=[side_effect_mw])
    @click.option("--env", type=click.Choice(["dev", "prod"]))
    def run(env):
        pass

    comp = ShellComplete(cli, {}, "cli", "_CLI_COMPLETE")
    vals = [c.value for c in comp.get_completions(["run", "--env"], "")]
    assert vals == ["dev", "prod"]
    assert mw_called == []


def test_completion_filter_inheritance_ordering_and_isolation():
    def root_filter(ctx, incomplete, items):
        # Filter out items ending with '-internal' and annotate help
        return [
            CompletionItem(i.value, type=i.type, help=f"root:{i.help or ''}")
            for i in items
            if not str(i.value).endswith("-internal")
        ]

    def leaf_filter(ctx, incomplete, items):
        # Reverse order and append a plain string item (must be coerced to CompletionItem)
        return [*reversed(items), "extra"]

    @click.group(completion_filter=root_filter)
    def cli():
        pass

    @cli.command(completion_filter=leaf_filter)
    @click.option("--target", type=click.Choice(["alpha", "beta-internal", "gamma"]))
    def build(target):
        pass

    @cli.command(completion_filter=leaf_filter, inherit_middleware=False)
    @click.option("--target", type=click.Choice(["alpha", "beta-internal"]))
    def raw_build(target):
        pass

    comp = ShellComplete(cli, {}, "cli", "_CLI_COMPLETE")
    built = comp.get_completions(["build", "--target"], "")
    assert [c.value for c in built] == ["gamma", "alpha", "extra"]
    assert all(isinstance(c, CompletionItem) for c in built)
    assert built[0].help.startswith("root:")

    raw = comp.get_completions(["raw-build", "--target"], "")
    assert [c.value for c in raw] == ["beta-internal", "alpha", "extra"]
    assert raw[0].help is None


def test_completion_filter_on_command_collection_source():
    def col_flt(ctx, incomplete, items):
        return [i for i in items if i.value != "secret"]

    def src_flt(ctx, incomplete, items):
        return [CompletionItem(f"{i.value}!") for i in items]

    @click.group(completion_filter=src_flt)
    def src():
        pass

    @src.command()
    @click.option("--mode", type=click.Choice(["fast", "secret"]))
    def go(mode):
        pass

    col = click.CommandCollection(sources=[src], completion_filter=col_flt)
    comp = ShellComplete(col, {}, "col", "_COL_COMPLETE")
    items = comp.get_completions(["go", "--mode"], "")
    assert [i.value for i in items] == ["fast!"]


def test_to_info_dict_backward_compatible():
    @click.command()
    def plain():
        pass

    @click.command(
        middleware=[lambda ctx, nxt: nxt()],
        inherit_middleware=False,
        completion_filter=lambda ctx, inc, items: items,
    )
    def configured():
        pass

    with click.Context(plain) as ctx:
        p_info = plain.to_info_dict(ctx)
    assert "middleware_count" not in p_info
    assert "inherit_middleware" not in p_info
    assert "has_completion_filter" not in p_info

    with click.Context(configured) as ctx:
        c_info = configured.to_info_dict(ctx)
    assert c_info["middleware_count"] == 1
    assert c_info["inherit_middleware"] is False
    assert c_info["has_completion_filter"] is True
