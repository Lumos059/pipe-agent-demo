"""接口出入参（Pydantic 模型）：给前端一份可生成类型声明的契约。"""
from pydantic import BaseModel, Field


class Option(BaseModel):
    label: str
    value: str


class TaskCard(BaseModel):
    project: str | None = None
    batch: str | None = None
    segment: str | None = None
    stepLabel: str | None = None
    done: int = 0
    total: int = 0
    dimension: str | None = None
    currentItem: str | None = None
    currentIndex: int | None = None
    weight: float | None = None
    progress: int = 0
    score: float | None = None
    level: str | None = None
    veto: bool = False


class ReportCard(BaseModel):
    """智能体生成的报告卡片（与 PC 端报告页同源，只是精简版）。"""

    kind: str                       # PROJECT | SEGMENT
    title: str
    reportNo: str | None = None
    generatedAt: str | None = None
    standardVersionNo: str | None = None
    batchNo: str | None = None
    score: float | None = None
    levelCode: str | None = None
    levelName: str | None = None
    completion: int | None = None
    veto: bool = False
    vetoHits: list[str] = []
    vetoCount: int | None = None
    redCount: int | None = None
    submitted: int | None = None
    total: int | None = None
    levelDist: list[dict] | None = None
    categoryStats: list[dict] | None = None
    dims: list[dict] | None = None
    issues: list[dict] | None = None
    url: str | None = None


class CompareCard(BaseModel):
    batchA: dict | None = None
    batchB: dict | None = None
    summary: dict | None = None
    rows: list[dict] = []
    url: str | None = None


class CapabilityItem(BaseModel):
    label: str
    say: str
    desc: str


class CapabilityGroup(BaseModel):
    group: str
    items: list[CapabilityItem]


class NavAction(BaseModel):
    path: str
    label: str


class ChatRequest(BaseModel):
    session_id: str | None = Field(default=None, description="为空则新建会话")
    user_id: str = "demo"
    text: str = Field(default="", description="用户这句话；空串返回开场白")
    project_id: int | None = Field(default=None, description="从项目工作台进入时的项目上下文")
    batch_id: int | None = Field(default=None, description="从项目工作台进入时的批次上下文")


class ChatResponse(BaseModel):
    session_id: str
    reply: str
    options: list[Option] = []
    card: TaskCard | None = None
    step: str | None = None
    intent: str | None = None        # 这句话走了哪条路（便于验收与排查）
    report: ReportCard | None = None
    compare: CompareCard | None = None
    speak: str | None = None
    autoSpeak: bool = False
    capabilities: list[CapabilityGroup] | None = None
    nav: NavAction | None = None


class ResetRequest(BaseModel):
    session_id: str | None = None
    project_id: int | None = None
    batch_id: int | None = None


class VoiceResponse(BaseModel):
    available: bool = False
    provider: str | None = None
    hint: str = ""


class SessionSummary(BaseModel):
    id: str
    title: str | None = None
    step: str | None = None
    summary: str | None = None
    last_intent: str | None = None
    message_count: int = 0
    created_at: str | None = None
    updated_at: str | None = None


class MessageItem(BaseModel):
    id: int
    role: str
    text: str | None = None
    intent: str | None = None
    payload: dict | None = None
    created_at: str | None = None


class SessionDetail(BaseModel):
    session: SessionSummary
    messages: list[MessageItem] = []
    card: TaskCard | None = None
