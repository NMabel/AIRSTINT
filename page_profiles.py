"""Saved driving profiles on the shared dashboard."""
import assign_page
import carbon_dashboard as cd
import input_map
import window_layout as wl


def profiles_new(panel):
    store = panel.s.get('input_profiles') or input_map.new_store()
    profiles = store['profiles']
    active = assign_page.active(store)
    pages = (len(profiles) + 3) // 4
    page = min(panel.ui['profiles_view'], pages - 1)
    panel.lbl(184, 160, 'Your profiles', 19, cd.DIM)
    for index, profile in enumerate(profiles[page * 4:page * 4 + 4], page * 4):
        x, y = 184 + (index % 2) * 576, 238 + ((index % 4) // 2) * 318
        wl.card(panel, (x, y, x + 552, y + 290))
        current = profile is active
        values = panel.s if current else (profile.get('setup') or {}).get('settings', {})
        panel.fit(x + 24, y + 48, profile['name'], 40, cd.WHITE, max_width=500, align='l')
        panel.lbl(x + 24, y + 95, 'Active' if current else 'Saved profile', 18, cd.DIM)
        if all(type(values.get(key)) in (int, float) and 0 < values[key] < 1000 for key in ('steering_range', 'wheel_width')):
            diameter = round(values['wheel_width'] * 100)
            lock = round(values['steering_range'] * 2)
            panel.text(x + 24, y + 143, f'{diameter} cm wheel · {lock}° lock to lock', 24, cd.SILVER)
        bindings = sum(len(layer) for layer in profile['layers'])
        panel.text(x + 24, y + 170, f'{bindings} bindings', 23, cd.SILVER)
        panel.key((x + 24, y + 192, x + 270, y + 268), 'IN USE' if current else 'USE',
                  f'profile:use:{index}', disabled=current, on=current, size=24)
        panel.key((x + 284, y + 192, x + 528, y + 268), 'DUPLICATE',
                  f'profile:copy:{index}', disabled=len(profiles) >= 24, size=24)

    if pages > 1:
        panel.key((184, 904, 290, 980), '‹', f'profiles:{max(0, page - 1)}', disabled=page == 0, size=34)
        panel.text(380, 942, f'{page + 1} / {pages}', 25, cd.SILVER, align='c')
        panel.key((470, 904, 576, 980), '›', f'profiles:{min(pages - 1, page + 1)}', disabled=page == pages - 1, size=34)

    wl.card(panel, (1336, 238, 1872, 950))
    panel.text(1360, 280, 'What a profile saves', 33, cd.WHITE, 'display')
    for i, name in enumerate(('Wheel size and position', 'Steering feel', 'Bindings', 'Touch, press and hold rules', 'Game output')):
        y = 352 + i * 65
        panel.led(1372, y, 'go')
        panel.fit(1394, y, name, 24, cd.SILVER, kind='body', max_width=440, align='l')
    panel.key((1360, 696, 1848, 772), 'NEW FROM CURRENT', 'profile:new', disabled=len(profiles) >= 24, size=25)
    panel.key((1360, 788, 1599, 864), 'IMPORT', 'profile_import', size=23, disabled=panel.vr or len(profiles) >= 24)
    panel.key((1609, 788, 1848, 864), 'EXPORT ACTIVE', 'profile_export', size=23, disabled=panel.vr)
    panel.text(1360, 899, 'Output changes apply when controls restart.', 20, cd.DIM)
