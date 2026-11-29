"""Russian user-facing explanations; raw source codes remain in JSON."""
import math
import re

LABELS={
"ENGINEERING_CHECK_WITHIN":"Критерии выполнены",
"ENGINEERING_CRITERION_NOT_SATISFIED":"Критерий не выполнен",
"NOT_EVALUATED_OR_UNRESOLVED":"Не рассчитано",
"ENGINEERING_CHECK_WITHIN_ONLY":"Механические критерии выполнены в проверенном интервале",
"MECHANICAL_LIMIT_NOT_SATISFIED":"Механический критерий не выполнен",
"ENGINEERING_CHECK_UNRESOLVED":"Механический расчёт не завершён",
"METHOD_INTERPRETATIONS_NOT_EXTERNALLY_APPROVED":"Принятые инженерные интерпретации СП требуют согласования.",
"ORTHOGONAL_RESISTANCE_AND_BOND_REVIEW_REQUIRED":"Требуется проверка сопротивления в другой плоскости, сцепления и анкеровки.",
"PROJECT_SOURCE_NOT_DOCUMENTED":"Проектное происхождение исходных данных не подтверждено.",
"NATURAL_SAND_ASSUMPTION":"Природный песок принят по умолчанию.",
"UNQUALIFIED_ANNEX_L_INPUTS":"Влажность или состав заполнителя не подтверждены для нормативной оценки по приложению Л.",
"UNRESOLVED_ANNEX_L":"Проверка по приложению Л не завершена.",
"ANNEX_L_CRITERION_WITHIN":"Критерий приложения Л выполнен в принятой модели.",
"PROTECTION_REQUIRED_NOT_MODELLED":"F > 4: требуются защитные мероприятия по Л.6; они не учтены в расчёте.",
"THERMAL_ANNEX_L_MOISTURE_MISMATCH":"Влажность в приложениях К и Л не согласована.",
"UNRESOLVED_HISTORY":"История несущей способности не завершена.",
"LIMIT_RESOLUTION_NOT_CONFIRMED":"Интервал перехода не подтверждён уточнением дискретизации.",
"BENDING_SYMMETRY_PLANE_NOT_ESTABLISHED_PURE_AXIAL":"Во всех сечениях My = Mz = 0. Центральное сжатие требует проверки обеих плоскостей с минимальным эксцентриситетом; не добавляйте фиктивный момент.",
"PURE_AXIAL_TWO_PLANE_SCOPE":"Для независимой проверки обеих плоскостей расположение арматуры должно удовлетворять требованиям текущего метода в каждой плоскости.",
"PURE_AXIAL_TWO_PLANE_UNRESOLVED":"Не удалось завершить независимую проверку обеих плоскостей центрального сжатия.",
"BIAXIAL_OR_MIXED_AXIS_BENDING_OUTSIDE_8_2_21":"Введены моменты в обеих плоскостях (в одном или разных сечениях). Текущий метод п. 8.2.21 допускает одну общую плоскость изгиба. Не обнуляйте действующие моменты для обхода ограничения.",
"REINFORCEMENT_NOT_IN_TWO_EXTREME_FACE_LAYERS":"Арматура не расположена в двух крайних слоях относительно заданной плоскости изгиба. Эта схема вне области реализованного метода.",
"EXTREME_REINFORCEMENT_LAYERS_NOT_SYMMETRIC":"Крайние слои арматуры не симметричны.",
"REINFORCEMENT_MIRROR_SYMMETRY_NOT_VERIFIED":"Зеркальная симметрия арматуры не подтверждена.",
"FOUR_FACE_SYMMETRIC_HEATING_REQUIRED":"Механический метод допускает только симметричный нагрев с четырёх сторон; тепловой расчёт оценивается отдельно.",
"MATERIAL_INPUTS":"Не удалось определить нормативные характеристики материала; проверьте класс, тип заполнителя и Ecm.",
"SECTION_CAPACITY_UNRESOLVED":"Решение равновесия редуцированного сечения не получено.",
"RETAINED_TEMPERATURE_OUTSIDE_CRITICAL_CONTOUR":"Температура внутри редуцированной области вышла за допустимый диапазон.",
"ORDINARY_HEAVY_CONCRETE_REQUIRED":"Требуется обычный тяжёлый бетон в поддерживаемом диапазоне прочности.",
"CRITICAL_TEMPERATURE":"Критическая температура бетона не определена.",
"OVERLAPPING_BARS":"Продольные стержни пересекаются.",
"BAR_CROSSES_SECTION_BOUNDARY":"Стержень пересекает границу сечения.",
"DUPLICATED_BAR_CENTRES":"Координаты центров стержней совпадают.",
"INVALID_REINFORCEMENT_GEOMETRY":"Некорректная геометрия армирования.",
"REINFORCEMENT_REQUIRED":"Не задано армирование.",
"DUPLICATE_BAR_IDS":"Повторяются обозначения стержней.",
"DUPLICATE_SECTION_IDS":"Повторяются обозначения сечений.",
"SECTION_POSITION_OUTSIDE_COLUMN":"Расчётное сечение находится за пределами длины колонны.",
"COMPLETE_FIRE_DESIGN_SECTION_ACTIONS_REQUIRED":"Не заданы пожарные усилия в расчётных сечениях.",
"ACTION_CONTRACT_REQUIRED":"Не определены необходимые условия расчётной схемы.",
"EXPLICIT_GEOMETRY_REQUIRED":"Не выбран метод редуцирования.",
"NEGATIVE_CREEP":"Отрицательное значение коэффициента ползучести недопустимо.",
"NET_STRIP_AREA_MISMATCH":"Не выполнен численный контроль площади редуцированных полос.",
"AXIAL_STRENGTH":"Превышена расчётная несущая способность при сжатии.",
"NOMINAL_STABILITY_DOMAIN":"Продольная сила достигла критической силы; формула увеличения момента неприменима.",
"NO_POSITIVE_BENDING_RESISTANCE":"Не получено положительное сопротивление изгибу.",
"axial":"Сжатие N/Nrd",
"nominal_x":"Устойчивость N/Ncr,y",
"nominal_y":"Устойчивость N/Ncr,z",
"bending":"Изгиб M/Mrd",
}
INTERPRETATIONS_RU={
"K5":"К.5: расстояние до поверхности арматуры плюс φ₂d, как в Mathcad (области 4110–4113). Текст СП не уточняет отсчёт до центра или поверхности.",
"K11":"К.11: относительная глубина ограничена сверху единицей согласно последнему предложению К.2.2 и Mathcad (область 4172); формулировка «не менее 1» противоречива.",
"geometry":"Редуцирование по внутреннему контуру критической изотермы либо равноплощадному кресту К.27. К.27 задаёт площадь, но не момент инерции; отрицательная глубина в начале нагрева для креста не разрешается.",
"material":"СП 2.02.05-2026, 8.2.18, таблицы 9–10: температурные коэффициенты в сохраняемой части сечения. Линейная интерполяция — инженерное допущение.",
"strain":"СП 2.02.05-2026, 8.2.20 и СП 5: гипотеза плоских сечений, параболическая диаграмма бетона. Местные температурные напряжения не учитываются; свободное симметричное расширение принято как допущение, а не доказательство выполнения 8.2.19.",
"stiffness":"СП 5, (8.54)–(8.62): номинальная жёсткость адаптирована с учётом температурных EI и средней прочности сохраняемой зоны. Это инженерная адаптация.",
"axis":"П. 8.2.21: одна общая плоскость симметрии, два крайних слоя арматуры. Проверка устойчивости в другой плоскости не заменяет двухосный расчёт сопротивления.",
"creep":"СП 5, (8.64): эффективные коэффициенты ползучести по двум осям. Пожарные усилия не пересочетаются.",
"spalling":"Приложение Л: при F > 4 требуются защитные мероприятия. Интерпретация единиц Л.5 условна; измеренная влажность или точные узлы таблицы Л.2 позволяют избежать этой неоднозначности."
}

def label(code):
    if code is None:return "Не определено"
    return LABELS.get(code,str(code))
def reason(raw):
    if not raw:return "Причина не указана в расчётной записи."
    parts=[]
    for p in str(raw).split(";"):
        p=p.strip()
        m=re.fullmatch(r"SECTION_(\d+)_(ACTION_INCOMPLETE_OR_INVALID|INVALID|NO_COMPRESSION)",p)
        if m:parts.append(f"Сечение {int(m.group(1))+1}: проверьте положительную сжимающую силу N и конечные значения моментов.")
        elif p in LABELS:parts.append(LABELS[p])
        elif re.fullmatch(r"[A-Z][A-Z_0-9]+",p):parts.append("Расчётный контроль не пройден (код: "+p+").")
        else:parts.append(p)
    return " ".join(parts)
def interval_text(r):
    v=r.get("engineering_limit_interval_min")
    return f"{v[0]}–{v[1]} мин" if v else "Не установлен"
def valid_u_rows(h):
    return [a for a in h["rows"] if a.get("U_engineering") is not None and math.isfinite(a["U_engineering"])]
def stop_text(h):
    rows=h["rows"]
    if h.get("first_unknown_minute") is not None:
        t=h["first_unknown_minute"]
        a=next((x for x in rows if x["t"]==t),rows[-1])
        prefix="Начальное состояние не рассчитано" if t==0 else "Расчёт остановлен"
        return f"{prefix} при t = {t} мин. "+reason(a.get("reason"))+" Это не установленное время потери несущей способности."
    if rows and rows[-1]["state"]=="ENGINEERING_CRITERION_NOT_SATISFIED":
        a=rows[-1]
        return f"Механический критерий не выполнен при t = {a['t']} мин. "+ " ".join(label(k) for k in a.get("governing_checks",[]))
    return "Последняя проверенная минута: "+str(h.get("last_within_minute"))+"."
