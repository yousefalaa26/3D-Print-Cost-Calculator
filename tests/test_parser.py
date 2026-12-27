from parser import parse_gcode_text
from config_manager import DEFAULT_CONFIG

def test_gcode_metadata():
 t="; estimated printing time (normal mode) = 3600\n; total filament used [g] = 12.5\n; total filament used [mm] = 4200\n; nozzle_diameter = 0.4\n; layer_height = 0.2\n"
 j=parse_gcode_text(t,"x.gcode",DEFAULT_CONFIG)
 assert j.total_grams==12.5 and j.print_seconds==3600 and not j.estimated

def test_relative_extrusion():
 t="M83\n;TYPE:Support\nG1 E10 F1200\n;TYPE:Outer wall\nG1 E20 F1200\n"
 j=parse_gcode_text(t,"x.gcode",DEFAULT_CONFIG)
 assert j.total_grams>0
