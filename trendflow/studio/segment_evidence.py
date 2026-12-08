"""Consume original validated role receipts; a pass label is insufficient."""
import json
import jsonschema
from ..agents import AgentRegistry
from ..collaboration import CollaborationStore
from ..collaboration.artifacts import ArtifactStore
from .imports import ImportedFile

PROFESSIONAL = {'visual_reviewer':'visual-review.json',
                'audiovisual_reviewer':'audiovisual-review.json',
                'audience_reviewer':'audience-review.json'}


def professional(ref, video_sha256, role_id):
    ref=ImportedFile.model_validate(ref)
    if role_id not in PROFESSIONAL or ref.kind!=PROFESSIONAL[role_id] or not ref.registry:
        raise ValueError('需要原专业岗位的完整 ArtifactStore 引用')
    p=ref.verify();report=json.loads(p.read_text(encoding='utf8'))
    role=AgentRegistry().get(role_id)
    jsonschema.validate(report,role.output_schema['properties']['deliverables']['properties'][ref.kind])
    if report.get('verdict')!='pass':raise ValueError('专业审片未通过；partial 不等于 pass')
    source=CollaborationStore(ref.registry)
    try:
        artifacts=ArtifactStore(source,max_file_bytes=512*1024**2)
        a,_=artifacts.verify(ref.production_id,ref.artifact_id)
        if a['creator_role']!=role_id or a['evidence_source']!='real' or not a.get('creator_task_id'):
            raise ValueError('不能将宿主文件、Mock 或手工 pass 冒充专业审片')
        task=source.task(ref.production_id,a['creator_task_id'])
        if task['status']!='completed' or a['artifact_id'] not in task.get('artifact_ids',[]):
            raise ValueError('原专业审核任务未正式完成登记')
        attempts=source.attempts(ref.production_id,a['creator_task_id'])
        if not any(x['status']=='completed' and x.get('evidence_source')=='real'
                   and x.get('result',{}).get('status')=='completed'
                   and x.get('result',{}).get('evidence_source')=='real'
                   and x.get('result',{}).get('validation_result',{}).get('passed') is True
                   for x in attempts):raise ValueError('缺少原真实调用及完整校验收据')
        pending=list(a['parent_artifact_ids']);seen=set();video=False
        while pending:
            aid=pending.pop()
            if aid in seen:continue
            seen.add(aid);parent,_=artifacts.verify(ref.production_id,aid)
            if parent['artifact_type']=='video' and parent['content_hash']==video_sha256:video=True
            pending.extend(parent['parent_artifact_ids'])
        if not video:raise ValueError('专业审片没有覆盖当前完整视频 SHA256')
        return {'role':role_id,'report_sha256':ref.sha256,'video_sha256':video_sha256,
                'artifact_id':a['artifact_id'],'task_id':a['creator_task_id'],'verdict':'pass'}
    finally:source.close()
