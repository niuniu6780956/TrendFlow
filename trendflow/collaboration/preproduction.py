"""A finite creative preproduction graph using supplied, validated external inputs."""
from .models import InputBinding,ProductionTask,TeamPlan

PREPRODUCTION_INPUTS={
    'art_director':['facts'],
    'motion_designer':['shots','art_direction'],
    'asset_researcher':['shots','assets'],
    'music_director':['story','music_analysis','video'],
    'voice_director':['script'],
    'editing_director':['shots','speech_timeline','music_analysis','assets'],
    'sound_designer':['shots','speech_timeline'],
}


def preproduction_plan(registry,pid,inputs,*,mock=False):
    """No technical executor, paid grant, missing-input placeholder or TTS invocation."""
    def external(kind):
        value=inputs[kind]
        return value if isinstance(value,InputBinding) else InputBinding(artifact_type=kind,artifact_id=value)
    def produced(kind,role,name,**projection):
        return InputBinding(artifact_type=kind,producer_task=role,output_name=name,**projection)
    tasks=[]
    for rid,kinds in PREPRODUCTION_INPUTS.items():
        role=registry.get(rid)
        bindings=[external('brief')]
        for kind in kinds:
            if kind=='art_direction':
                bindings.append(produced(kind,'art_director','art-direction.json',adapter='art_summary'))
            elif kind=='assets' and rid=='editing_director':
                bindings.append(produced(kind,'asset_researcher','asset-manifest.json',select=['assets']))
            else:
                bindings.append(external(kind))
        deps=[b.producer_task for b in bindings if b.producer_task]
        if rid=='editing_director':deps.extend(['music_director','voice_director'])
        if rid=='sound_designer':deps.append('voice_director')
        tasks.append(ProductionTask(task_id=rid,production_id=pid,role_id=rid,
            objective='依据已确认的文稿、分镜与实际来源完成本岗位前期策划；不生成视频、不合成配音、不宣称未执行的媒体验收。',
            required_artifacts=bindings,dependencies=list(dict.fromkeys(deps)),
            expected_artifacts=list(role.output_schema['properties']['deliverables']['properties']),
            output_budget=role.output_budget,timeout=min(role.timeout,120),stage='preproduction',
            gates=['script']))
    return TeamPlan(source='mock' if mock else 'user_approved',tasks=tasks,
        note='七岗独立前期子图。缺少实测时间线、合法素材、音乐分析或完整候选视频时保持阻塞；未授权真实请求。')
