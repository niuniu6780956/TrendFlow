"""Host policy cannot be elevated by task JSON, model text, or returned tool calls."""
from pathlib import Path
from .base import AgentBlocked

READ_TOOLS = {'news_lookup', 'controlled_search', 'source_fetch', 'asset_lookup', 'music_lookup'}
CODEX_TOOLS = {'workspace_read', 'workspace_write', 'approved_checks', 'render_existing_scene'}
REVIEWERS = {'visual_reviewer', 'audiovisual_reviewer', 'content_reviewer', 'audience_reviewer', 'fact_checker'}
VISUAL_ROLES = {'art_director', 'motion_designer', 'storyboard_director', 'animation_engineer', 'visual_reviewer'}
MEDIA_TYPES = {'image', 'audio', 'video'}


def safe_path(root, relative, *, exists=True):
    root = Path(root).resolve(); candidate = Path(relative)
    if candidate.is_absolute() or '..' in candidate.parts:
        raise AgentBlocked('failed', 'ARTIFACT_PATH_DENIED')
    path = root / candidate
    cursor = path
    while cursor != root:
        if cursor.is_symlink(): raise AgentBlocked('failed', 'ARTIFACT_SYMLINK_DENIED')
        cursor = cursor.parent
    if not path.resolve().is_relative_to(root) or (exists and not path.is_file()):
        raise AgentBlocked('failed', 'ARTIFACT_PATH_DENIED')
    return path


def check_permissions(role, task):
    if task.read_timeout is not None and task.read_timeout>=min(task.timeout,role.timeout):
        raise AgentBlocked('failed','READ_TIMEOUT_MUST_FIT_TASK_DEADLINE')
    allowed = set(role.allowed_tools)
    if role.model_family != 'Codex' and allowed & CODEX_TOOLS:
        raise AgentBlocked('failed', 'ROLE_PRIVILEGE_ESCALATION')
    if allowed - READ_TOOLS - CODEX_TOOLS: raise AgentBlocked('failed', 'UNKNOWN_ROLE_TOOL')
    if set(task.allowed_tools) - allowed: raise AgentBlocked('failed', 'TASK_PRIVILEGE_ESCALATION')
    for call in task.tool_requests:
        if call.name not in allowed or call.name not in task.allowed_tools:
            raise AgentBlocked('failed', 'TOOL_PERMISSION_DENIED')
    if role.role_id in REVIEWERS and any(a.artifact_type in ('creator_self_review', 'self_review', 'creator_rationale') for a in task.input_artifacts):
        raise AgentBlocked('failed', 'REVIEW_CONTEXT_CONTAMINATED')
    if task.max_output_tokens > role.output_budget or task.timeout > role.timeout:
        raise AgentBlocked('failed', 'TASK_BUDGET_EXCEEDS_ROLE_LIMIT')
