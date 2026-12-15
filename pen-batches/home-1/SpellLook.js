// SpellLook.js: the three looks of the spell home screen, as one table each.
//
// A look is the art of pen-ui/assets/spells/<look>/ (drawn by
// scripts/build_spell_assets.py) and these colours and fonts. CastleHome.qml
// names one look; the tiles and cards read its row.
//
//   night   星空金线: gold linework on a night sky.
//   glass   哥特彩窗: lancet windows whose glass is lit in each tile's colour.
//   letter  羊皮纸墨线: sepia ink on parchment, as a letter or a certificate.
//
// The fonts are the pen's: 思源宋体 is Source Han Serif SC Heavy, which the
// pen lists under its Chinese name; Noto Sans CJK SC Bold is a family of its
// own there; Gilroy Medium is the factory app's Latin face for digits.

var palettes = {
    "night": {
        "title": "思源宋体",
        "titleSize": 17,
        "sans": "Noto Sans CJK SC Bold",
        "digits": "Gilroy Medium",
        "label": "#f3ead2",
        "sub": "#a39bc4",
        "dim": "#7d76a0",
        "mark": "#d7b56c",
        "lit": "#ffe4a3",
        "line": "#d8cdae",
        "low": "#ff7a7a",
        "hub": "#ffd35e",
        "away": "#7ec8ff"
    },
    "glass": {
        "title": "思源宋体",
        "titleSize": 17,
        "sans": "Noto Sans CJK SC Bold",
        "digits": "Gilroy Medium",
        "label": "#f1e8d2",
        "sub": "#a89e9a",
        "dim": "#857c8c",
        "mark": "#d9c9a4",
        "lit": "#fff0c8",
        "line": "#d9c9a4",
        "low": "#ff8a7a",
        "hub": "#ffd35e",
        "away": "#8fd0ff"
    },
    "letter": {
        "title": "思源宋体",
        "titleSize": 17,
        "sans": "Noto Sans CJK SC Bold",
        "digits": "Gilroy Medium",
        "label": "#2f2116",
        "sub": "#7a6650",
        "dim": "#a08f78",
        "mark": "#5a4430",
        "lit": "#1f6f4b",
        "line": "#3a2a1b",
        "low": "#8a1f2b",
        "hub": "#1f6f4b",
        "away": "#2f4f8f"
    }
};

// The row of one look, with "night" for a name the art does not have.
function palette(look) {
    return palettes[look] || palettes.night;
}
