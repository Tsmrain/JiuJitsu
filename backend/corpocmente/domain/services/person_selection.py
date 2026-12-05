from typing import Any, Dict, List, Optional


def determinar_rol_vertical(
    personas_detectadas: List[Dict[str, Any]],
    persona_idx: Optional[int],
) -> Optional[str]:
    """
    Determina si la persona seleccionada está arriba ('arriba') o abajo ('abajo')
    en la escena comparando su centro vertical contra la otra persona detectada.
    Retorna None si no hay al menos 2 personas válidas con bbox.
    """
    if persona_idx is None or not personas_detectadas or len(personas_detectadas) < 2:
        return None

    elegida = next((p for p in personas_detectadas if p.get("idx") == persona_idx), None)
    if not elegida or not elegida.get("bbox") or len(elegida["bbox"]) != 4:
        return None

    otras = [
        p for p in personas_detectadas
        if p.get("idx") != persona_idx and p.get("bbox") and len(p["bbox"]) == 4
    ]
    if not otras:
        return None

    cy_elegida = (float(elegida["bbox"][1]) + float(elegida["bbox"][3])) / 2.0
    # Si hubiera más de una adicional por cualquier motivo, comparar contra la principal restante
    cys_otras = [(float(p["bbox"][1]) + float(p["bbox"][3])) / 2.0 for p in otras]
    cy_otra = sum(cys_otras) / len(cys_otras)

    if abs(cy_elegida - cy_otra) < 1e-3:
        return None

    # En coordenadas de imagen (y=0 arriba), menor Y significa más arriba en el cuadro
    return "arriba" if cy_elegida < cy_otra else "abajo"


def enriquecer_roles_verticales(personas: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Anota 'rol' ('arriba' | 'abajo') en cada persona detectada cuando hay 2 personas."""
    if not personas or len(personas) != 2:
        return personas
    for p in personas:
        p["rol"] = determinar_rol_vertical(personas, p.get("idx"))
    return personas


def mensaje_rol_incorrecto(
    rol_esperado: str,
    rol_elegido: str,
    idioma: str = "es",
) -> str:
    """Construye un mensaje claro para pedir al alumno seleccionar a la otra persona."""
    lang = (idioma or "es").lower().strip()
    if lang in ("pt", "portuguese", "português", "portugues"):
        esp_pt = "de cima" if rol_esperado == "arriba" else "de baixo"
        elg_pt = "de cima" if rol_elegido == "arriba" else "de baixo"
        return (
            f"Para esta técnica, o professor selecionou a pessoa {esp_pt}, "
            f"mas você selecionou a pessoa {elg_pt}. Por favor, selecione a outra pessoa."
        )
    if lang in ("en", "english"):
        esp_en = "top" if rol_esperado == "arriba" else "bottom"
        elg_en = "top" if rol_elegido == "arriba" else "bottom"
        return (
            f"For this technique the instructor selected the {esp_en} person, "
            f"but you selected the {elg_en} person. Please select the other person."
        )
    return (
        f"Para esta técnica el profesor seleccionó a la persona de {rol_esperado}, "
        f"pero seleccionaste a la persona de {rol_elegido}. Por favor selecciona a la otra persona."
    )
