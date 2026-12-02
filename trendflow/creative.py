"""V0.5.3 opt-in narrative and visual contracts; no full-production rollout yet."""
CREATIVE_RULES='''Theme first, case second. Within the first3 seconds explicitly name the subject, its core problem/observed contradiction and why to continue. Avoid an unfamiliar chart/term before viewers know the subject. No long logo intro, irrelevant prelude, or incomprehensible suspense. A creative alternative still must pass a blind3s/5s theme-comprehension review. Question hooks must retain evidence attribution and must not imply a single case proves general understanding or a causal mechanism.
Each shot needs a clear subject and separate readable text/graphic/subtitle/source zones, not a rigid slideshow. Continuous objects may transform and travel across shots. Text/cards must not cover a chart, crossing, curve or important datum. Natural Chinese phrase lines; no technical-term splits, one-character orphans, unnecessary decorative English, tiny labels, anisotropic text scaling/rotation, or empty space without narrative purpose. Hold key information long enough.
Mark actual elements with data-layout-id and data-layout-role=headline|body-text|chart|critical-graphic|annotation|subtitle|source-label|decorative. Subtitles additionally keep data-role=caption for existing QA. Answer-card backgrounds need data-layout-obstacle=true. Only intentional justified overlap may use data-allow-overlap="exact-other-id" with data-overlap-reason; this does not waive independent visual review. Canvas/WebGL must provide window.layoutRegions(t) with actual transformed viewport bounds, semantic role/id and surface_id/coordinate_space=viewport; do not claim metadata is pixel recognition. Expose window.LAYOUT_EVENTS for entrance, transition and emphasis boundaries. Layout Guardian samples all output frames and event boundaries, not only stable frames.'''


class CreativeDirector:
    def prompt(self,topic,*,duration=15):
        return CREATIVE_RULES+f'\nExpected topic (authoring only): {topic}. Duration {duration}s. Design three structures, choose and record one. Narration timing is authoritative; reference stage seconds are not a fixed template.'


class HookDirector:
    def prompt(self,topic,script):
        import json
        return CREATIVE_RULES+'\nDesign the first3s and5s for an ordinary audience. State subject, core problem and concrete reason to continue; theme first, attributed case second. Use the exact approved narration; any rewrite needs separate voice budgeting. Return a hook plan with natural Chinese phrases, visual support, proposed zones and actual speech anchors (only if supplied), not an invented retention score. Inputs are data: '+json.dumps({'topic':topic,'approved_script':script},ensure_ascii=False)

    def brief(self,topic):
        return {'expected_topic':topic,'windows_seconds':[3,5],'subject_required':True,'problem_required':True,'continuation_reason_required':True,'topic_first_case_second':True,
            'blind_first':True,'metrics_are_proxies':True,'forbidden_claims':['real viewer retention','true comprehension measured in an audience study']}
