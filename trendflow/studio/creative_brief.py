"""Shared editable visual contract. Preferences advise, current requests win."""
import re
from pydantic import Field,field_validator
from ..agents.base import Strict
from ..collaboration.store import digest


class CreativeBrief(Strict):
    palette: list[str] = Field(default_factory=lambda:['#0b1721','#e8f2e9','#70e0bb','#f5be69'],min_length=4,max_length=8)
    font: str = 'Noto Sans SC'
    title_size: int = Field(default=100,ge=48,le=180)
    caption_size: int = Field(default=46,ge=40,le=80)
    layout: str = 'Asymmetric editorial composition; visual content above subtitle safe area'
    motion: str = 'Continuous deterministic easing, direct state from time; no wall clock'
    transition: str = 'Shared spatial movement and matching palette; avoid abrupt blank frames'
    music: str = 'Licensed instrumental; narration first, shared music clock across chapters'
    voice: str = 'Reuse locked real narration without trimming or rate changes'
    pacing: str = 'Show topic immediately, maintain meaningful motion after narration'
    forbidden: list[str] = Field(default_factory=lambda:['text overlap','tiny decorative text','random motion','unlicensed assets','automatic applause'])
    source: str = 'Current user D.4 requirements; editable engineering baseline'
    @field_validator('palette')
    @classmethod
    def valid_palette(cls,value):
        if any(not re.fullmatch('#[0-9a-fA-F]{6}',color) for color in value):raise ValueError('Palette requires RGB hex colors')
        return value
    @property
    def signature(self):return digest(self.model_dump())
