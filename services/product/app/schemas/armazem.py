from pydantic import BaseModel, ConfigDict, Field


class ArmazemCreate(BaseModel):
    codigo: str = Field(pattern=r"^[A-Z0-9-]{2,20}$", examples=["CD-SSA"])
    nome: str = Field(min_length=2, max_length=120, examples=["CD Salvador"])
    cidade: str | None = Field(default=None, max_length=80)
    uf: str | None = Field(default=None, pattern=r"^[A-Z]{2}$")
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)


class ArmazemRead(ArmazemCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int
