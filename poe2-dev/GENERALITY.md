{
 "hardcodedHits": [],
 "cases": [
  {
   "skillId": "EvisceratePlayer",
   "desc": "物理近战",
   "ok": true,
   "tags": [
    "attack",
    "melee",
    "area",
    "physical",
    "crit"
   ],
   "familyCount": 12,
   "familyKeys": [
    "id",
    "line",
    "name_cn",
    "pob2",
    "tags",
    "weight"
   ],
   "families": [
    "area_eff",
    "attack_elem",
    "attack_inc",
    "attack_speed",
    "crit_chance",
    "crit_damage",
    "melee_elem",
    "melee_inc",
    "phys_added",
    "phys_inc",
    "crit_trigger",
    "phys_to_elem"
   ],
   "profiles": [
    "physical_attack",
    "melee_attack"
   ],
   "profilePrefix": {
    "physical_attack": [
     "phys_added",
     "phys_inc",
     "phys_to_elem"
    ],
    "melee_attack": [
     "phys_added",
     "melee_elem",
     "phys_to_elem"
    ]
   },
   "profileSuffix": {
    "physical_attack": [
     "attack_speed",
     "crit_chance",
     "crit_damage"
    ],
    "melee_attack": [
     "attack_speed",
     "area_eff",
     "crit_chance",
     "crit_damage"
    ]
   }
  },
  {
   "skillId": "EyeOfWinterPlayer",
   "desc": "冰霜法术投射",
   "ok": true,
   "tags": [
    "spell",
    "projectile",
    "cold",
    "totem",
    "trigger"
   ],
   "familyCount": 6,
   "familyKeys": [
    "id",
    "line",
    "name_cn",
    "pob2",
    "tags",
    "weight"
   ],
   "families": [
    "cast_speed",
    "cold_added",
    "cold_inc",
    "projectile_inc",
    "spell_inc",
    "cold_pen"
   ],
   "profiles": [
    "cold_spell",
    "ranged_spell"
   ],
   "profilePrefix": {
    "cold_spell": [
     "cold_added",
     "cold_inc"
    ],
    "ranged_spell": [
     "projectile_inc",
     "spell_inc"
    ]
   },
   "profileSuffix": {
    "cold_spell": [
     "cast_speed",
     "crit_chance",
     "crit_damage",
     "cold_pen"
    ],
    "ranged_spell": [
     "cast_speed",
     "crit_chance",
     "crit_damage"
    ]
   }
  }
 ]
}