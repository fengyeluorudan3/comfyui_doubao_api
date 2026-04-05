import asyncio
import threading
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Any


@dataclass
class InputSpec:
    type_name: Any
    name: str
    optional: bool = False
    config: dict = field(default_factory=dict)


@dataclass
class OutputSpec:
    type_name: Any
    display_name: str | None = None


class Schema:
    def __init__(
        self,
        node_id: str,
        display_name: str,
        category: str,
        inputs: list[InputSpec],
        outputs: list[OutputSpec],
        hidden: list[Any] | None = None,
        is_experimental: bool = False,
        is_output_node: bool = False,
        **kwargs,
    ):
        self.node_id = node_id
        self.display_name = display_name
        self.category = category
        self.inputs = inputs
        self.outputs = outputs
        self.hidden = hidden
        self.is_experimental = is_experimental
        self.is_output_node = is_output_node
        self.extra = kwargs

        for key, value in kwargs.items():
            setattr(self, key, value)


class _NumberDisplay:
    number = "number"


class _BaseType:
    TYPE_NAME = "*"

    @classmethod
    def Input(cls, name: str, optional: bool = False, **kwargs) -> InputSpec:
        return InputSpec(cls.TYPE_NAME, name, optional=optional, config=kwargs)

    @classmethod
    def Output(cls, display_name: str | None = None) -> OutputSpec:
        return OutputSpec(cls.TYPE_NAME, display_name=display_name)


class String(_BaseType):
    TYPE_NAME = "STRING"


class Int(_BaseType):
    TYPE_NAME = "INT"


class Float(_BaseType):
    TYPE_NAME = "FLOAT"


class Boolean(_BaseType):
    TYPE_NAME = "BOOLEAN"


class Image(_BaseType):
    TYPE_NAME = "IMAGE"


class Video(_BaseType):
    TYPE_NAME = "VIDEO"


class Combo:
    @staticmethod
    def Input(name: str, options: list[str], default: str | None = None, optional: bool = False, **kwargs) -> InputSpec:
        config = dict(kwargs)
        if default is not None:
            config["default"] = default
        return InputSpec(list(options), name, optional=optional, config=config)


class MultiType:
    @staticmethod
    def Input(primary: InputSpec, types: list[Any] | None = None, **kwargs) -> InputSpec:
        # 旧版 ComfyUI 没有 MultiType，退化为通配输入。
        config = dict(primary.config)
        config.update(kwargs)
        return InputSpec("*", primary.name, optional=primary.optional, config=config)


class _CustomType:
    def __init__(self, name: str):
        self.name = name

    def Input(self, name: str, optional: bool = False, **kwargs) -> InputSpec:
        return InputSpec(self.name, name, optional=optional, config=kwargs)

    def Output(self, display_name: str | None = None) -> OutputSpec:
        return OutputSpec(self.name, display_name=display_name)


def Custom(name: str) -> _CustomType:
    return _CustomType(name)


class Hidden:
    unique_id = "UNIQUE_ID"
    prompt = "PROMPT"


def NodeOutput(*items):
    return tuple(items)


def _run_coro_sync(coro):
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)

    holder: dict[str, Any] = {}

    def _runner():
        try:
            holder["result"] = asyncio.run(coro)
        except Exception as exc:
            holder["error"] = exc

    t = threading.Thread(target=_runner, daemon=False)
    t.start()
    t.join()

    if "error" in holder:
        raise holder["error"]
    return holder.get("result")


class ComfyNode:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {}, "optional": {}}

    @classmethod
    def IS_CHANGED(cls, **kwargs):
        return float("NaN")

    @classmethod
    def VALIDATE_INPUTS(cls, **kwargs):
        return True

    def run(self, *args, **kwargs):
        result = self.__class__.execute(*args, **kwargs)
        if asyncio.iscoroutine(result):
            return _run_coro_sync(result)
        return result

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)

        cls.hidden = SimpleNamespace(unique_id=None, prompt=None)

        define_schema = getattr(cls, "define_schema", None)
        if not callable(define_schema):
            return

        schema = define_schema()
        if schema is None:
            return

        required: dict[str, tuple[Any, dict]] = {}
        optional: dict[str, tuple[Any, dict]] = {}

        for input_spec in schema.inputs or []:
            config = dict(input_spec.config or {})
            entry = (input_spec.type_name, config)
            if input_spec.optional:
                optional[input_spec.name] = entry
            else:
                required[input_spec.name] = entry

        cls.INPUT_TYPES = classmethod(lambda _cls: {"required": required, "optional": optional})
        cls.RETURN_TYPES = tuple(output.type_name for output in (schema.outputs or []))
        cls.RETURN_NAMES = tuple(
            (output.display_name or f"output_{idx + 1}")
            for idx, output in enumerate(schema.outputs or [])
        )
        cls.CATEGORY = schema.category
        cls.FUNCTION = "run"
        cls.OUTPUT_NODE = bool(getattr(schema, "is_output_node", False))
        cls.EXPERIMENTAL = bool(getattr(schema, "is_experimental", False))
        if hasattr(schema, "api_node"):
            cls.API_NODE = getattr(schema, "api_node")


class io:
    Schema = Schema
    NodeOutput = staticmethod(NodeOutput)
    NumberDisplay = _NumberDisplay
    Hidden = Hidden
    ComfyNode = ComfyNode

    String = String
    Int = Int
    Float = Float
    Boolean = Boolean
    Combo = Combo
    Image = Image
    Video = Video
    MultiType = MultiType
    Custom = staticmethod(Custom)
