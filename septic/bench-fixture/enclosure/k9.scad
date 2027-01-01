// K.9 mechanical trial, in mm. Front = DAS, rear = J1, left = Pico USB.
// Print each part separately, as exported. See README before printing.
part = "exploded"; // [base,lid,carrier,gauge,screw-test,closed,open,exploded]
wall = 0.8; // [0.8,1.2]
floor_skin = 1.0;
lid_skin = 1.0;
pilot = 2.5; // Finish with an M3 tap after checking the trial post.
clearance = 3.6;
// Total change in printed hole pitch [long, short] for a measured trial.
// Keep this at zero for a new printer. Use the same trim on base and gauge.
pitch_trim = [0,0];
seat_pilot = 2.4; // Starting diameter for a 3 mm plastic thread-forming screw.
// Blind marks only. Size the final openings to the actual cables and fittings.
usb_z = 21;
setup_z = 42;
power_z = 24;
das_z = 27;

/* [Hidden] */
$fn = 36;
eps = 0.02;
L = 170;
W = 130;
H = 58;
R = 5.2;
edge_bevel = 0.6;
vent_bevel = 0.3;
carrier_z = 30;
tray = 1.6;
standoff_h = 8;
board_z = floor_skin + standoff_h;
pcb = [150,110,1.6];
// Transform KiCad coordinates from the front view to the printing plane.
function board(x,y) = [10+x-40, W-10-(y-35)];
main_holes = [for(x=[44.25,185.75],y=[39.25,140.75]) board(x,y)];
// Keep the PCB reference and all other case features at their drawing positions.
seat_holes = [for(p=main_holes)
    [p.x + sign(p.x-L/2)*pitch_trim.x/2, p.y + sign(p.y-W/2)*pitch_trim.y/2]];
lid_holes = [for(x=[R,L-R],y=[R,W-R]) [x,y]];
supports = [[129,R],[129,W-R],[L-R,W/2]];
// Trial edge clamp positions. No holes through the Omnixie.
clamps = [[117.6,46.5],[117.6,83.5],[154.4,58.5],[154.4,71.5]];
j1_x = board(138,39.2).x;
j8_x = board(73.5,39.2).x; // Pads only. USB powers the Pico and relay inputs.
usb_y = board(41.87,63.69-8.89).y;
das_x = board(93.5,132.15).x;
assert(wall >= 0.8 && wall <= 1.2);
assert(floor_skin >= 1 && lid_skin >= 1);
assert(pilot > 2 && pilot < 3 && clearance >= 3.2 && clearance <= 4);
assert(seat_pilot > 2 && seat_pilot < 3);
assert(standoff_h - (8 - pcb.z) >= 1.5, "Leave tip clearance for an 8 mm screw");
assert(carrier_z - board_z - pcb.z >= 19 && H - carrier_z >= 28);
assert(usb_z >= 12 && usb_z <= 30 && power_z >= 15 && power_z <= 35 && das_z >= 16 && das_z <= 36);

module rounded(x,y,w,d,r,h) {
    translate([x+r,y+r,0]) linear_extrude(h)
        offset(r=r) square([w-2*r,d-2*r]);
}

// Both outside faces print on the bed. The 45 degree bevel follows the
// 5.2 mm corners and leaves the opposite face full size for the lid joint.
module case_blank(h) {
    hull() for(x=[R,L-R],y=[R,W-R]) translate([x,y,0]) {
        cylinder(r1=R-edge_bevel,r2=R,h=edge_bevel);
        translate([0,0,edge_bevel]) cylinder(r=R,h=h-edge_bevel);
    }
}

module bores(points,d,h) {
    for(p=points) translate([p.x,p.y,-eps]) cylinder(d=d,h=h+2*eps);
}

// The pilot stops at the intact floor. Flare the foot and ease the screw entry.
module board_seat() {
    difference() {
        union() {
            translate([0,0,floor_skin-eps]) cylinder(d1=8,d2=6.4,h=.8+eps);
            cylinder(d=6.4,h=board_z);
        }
        translate([0,0,floor_skin]) cylinder(d=seat_pilot,h=standoff_h+eps);
        translate([0,0,board_z-.4]) cylinder(d1=seat_pilot,d2=3.2+2*eps,h=.4+eps);
    }
}

module board_seats() {
    for(p=seat_holes) translate(p) board_seat();
}

// Separate 1.6 mm test ring substitutes for the PCB when trying a screw.
module screw_test() {
    union() {
        rounded(0,0,18,14,2,floor_skin);
        translate([9,7]) board_seat();
    }
    translate([28,7,0]) difference() {
        cylinder(d=12,h=pcb.z);
        bores([[0,0]],clearance,pcb.z);
    }
}

// Hollow lower stem, taper and a solid roof below the blind pilot.
module post(p,h) {
    translate([p.x,p.y,0]) difference() {
        cylinder(r=3.7,h=h);
        translate([0,0,floor_skin]) cylinder(r=2.5,h=h-15-floor_skin);
        translate([0,0,h-15-eps]) cylinder(r1=2.5,r2=0.3,h=2.2);
        translate([0,0,h-11]) cylinder(d=pilot,h=11+eps);
    }
    if(p.x==R) translate([0,p.y-.8,0]) cube([R-3,1.6,h]);
    if(p.x==L-R) translate([L-R+3,p.y-.8,0]) cube([R-3,1.6,h]);
    if(p.y==R) translate([p.x-.8,0,0]) cube([1.6,R-3,h]);
    if(p.y==W-R) translate([p.x-.8,W-R+3,0]) cube([1.6,R-3,h]);
}

// Solid inner screens and closed ends interrupt straight horizontal access.
// Each vent pocket opens upward. Only the 2 mm slot width needs bridging.
module screen(y,len,h) {
    translate([5,y,0]) cube([1.2,len,h]);
    for(k=[y,y+len-1.2]) translate([0,k,0]) cube([5.4,1.2,h]);
}
// Semicircular ends keep the 2 mm throat. Inset the two arc centers by
// pi/4 mm each so their combined area replaces the lost rectangle.
module vent_cut(h,depth,outer_r) {
    hull() for(z=[PI/4,h-PI/4])
        translate([-eps,0,z]) rotate([0,90,0])
            cylinder(r1=outer_r,r2=1,h=depth+eps,$fn=24);
}

// Only the outer 0.3 mm of the wall flares out around the opening.
module slots(y,n,z,h) {
    for(i=[0:n-1]) translate([0,y+5+4*i,z]) {
        vent_cut(h,wall+eps,1);
        vent_cut(h,vent_bevel,1+vent_bevel+eps);
    }
}
module right() { translate([L,0,0]) mirror([1,0,0]) children(); }
module back() { translate([0,W,0]) mirror([0,1,0]) children(); }
module left() { translate([0,W,0]) rotate([0,0,-90]) children(); }

// Reinforced drill zones with shallow exterior dimples.
module pad(x,width,z) {
    translate([x-width/2,0,0]) cube([width,2,z+10]);
}
module mark(x,z) {
    translate([x,-eps,z]) rotate([-90,0,0]) cylinder(d=2.2,h=0.6+eps);
}

module base() {
    difference() {
        case_blank(H);
        // Keep all web and pad ends inside the chamfered outer surface.
        difference() {
            translate([0,0,floor_skin])
                rounded(wall,wall,L-2*wall,W-2*wall,R-wall,H);
            // Stiffen the thin faces with a rim and short webs.
            translate([0,0,H-2]) difference() {
                rounded(0,0,L,W,R,2);
                translate([0,0,-eps]) rounded(1.2,1.2,L-2.4,W-2.4,R-1.2,2+2*eps);
            }
            for(x=[29,83,146]) {
                translate([x,0,0]) cube([1.2,2.6,H]);
                translate([x,W-2.6,0]) cube([1.2,2.6,H]);
            }
            for(p=lid_holes) post(p,H);
            for(p=supports) post(p,carrier_z);
            board_seats();
            screen(14,65,26);
            right() for(y=[12,76]) screen(y,42,53);
            pad(das_x,28,das_z);
            back() pad(j1_x,18,power_z);
            left() pad(W-usb_y,24,setup_z);
        }
        slots(14,14,7,13);
        right() for(y=[12,76]) slots(y,9,31,16);
        mark(das_x,das_z);
        back() mark(j1_x,power_z);
        left() for(z=[usb_z,setup_z]) mark(W-usb_y,z);
    }
}

// Print with the outside face on glass. The corner posts meet the flat skin.
module lid() {
    difference() {
        union() {
            case_blank(lid_skin);
            for(y=[5,125]) translate([11,y-.6,lid_skin-eps]) cube([148,1.2,2+eps]);
            for(x=[36,83,108]) translate([x-.6,5,lid_skin-eps]) cube([1.2,120,2+eps]);
        }
        bores(lid_holes,clearance,lid_skin+3);
    }
}

// Three support points outside the K.9 footprint. Remove shelf as one piece.
module shelf() {
    difference() {
        union() {
            rounded(112.6,37,46.8,56,3,tray);
            hull() for(i=[0,1]) translate(supports[i]) cylinder(r=3.3,h=tray);
            hull() for(x=[158,L-R]) translate([x,W/2]) cylinder(r=3.3,h=tray);
            for(x=[126.2,130.6]) for(y=[10,92])
                translate([x,y,tray-eps]) cube([1.2,28,2.4+eps]);
            for(y=[40.4,89.6]) translate([121.4,y-.8,tray-eps]) cube([4.2,1.6,9+eps]);
        }
        bores(concat(supports,clamps),clearance,tray+1);
    }
}

// Duplicate the floor and all four blind mounting posts on a thin frame.
module gauge() {
    difference() {
        union() {
            translate([10,10,0]) cube([pcb.x,pcb.y,floor_skin]);
            translate([1,18,0]) cube([10,8,floor_skin]);
            // Support the entire flared foot when pitch trim moves it past the frame edge.
            for(p=seat_holes) translate(p) cylinder(d=8,h=floor_skin);
            board_seats();
        }
        translate([0,0,-eps]) rounded(16.5,16.5,137,97,4,floor_skin+2*eps);
    }
    translate([5,22,0]) difference() {
        cylinder(r=3.7,h=12);
        translate([0,0,1]) cylinder(d=pilot,h=12);
    }
}

// Simplified placement references only. Never export these as print parts.
module fixture() {
    color("#157257") translate([0,0,board_z]) difference() {
        rounded(10,10,pcb.x,pcb.y,3.5,pcb.z);
        bores(main_holes,3.2,pcb.z);
        translate([0,0,-eps]) {
            rounded(51.9,92.8,16.1,14.8,.65,2);
            for(i=[0:11]) rounded(20.52+8*i,49.25,5.96,1.9,.78,2);
        }
    }
    // W1 on the underside. Check actual insulation and bends at the rear left seat.
    wire = [board(41.87,45.91),board(43.6,43.55),board(64.1,43.55),board(68.5,39.2)];
    color("Turquoise") for(i=[1:len(wire)-1]) hull()
        for(p=[wire[i-1],wire[i]]) translate([p.x,p.y,board_z-.7]) sphere(d=1.4);
    top = board_z+pcb.z;
    color("Ivory") for(p=main_holes)
        translate([p.x,p.y,top]) cylinder(d=5.8,h=2.4);
    color("Goldenrod") for(p=concat(
            [for(x=[j8_x,j1_x],dx=[-5,5]) [x+dx,115.8]],
            [for(i=[0:13]) [15.5+8*i,22.85]],
            [[135,18.45],[145,18.45],[155.35,102],[155.35,92]]))
        translate([p.x,p.y,top]) cylinder(d=3.8,h=.15);
    color("#32ac71") translate([10.5,usb_y-10.5,top+8.4]) cube([51,21,1.2]);
    color("Silver") translate([9,usb_y-3.5,top+9.6]) cube([6,7,3]);
    for(y=[91.31,109.09]) {
        color("#233649") translate([10.6,y-1.2,top]) cube([50.8,2.4,8.4]);
        color("Gold") for(i=[0:19]) translate([11.87+i*2.54,y,top+9.6]) cylinder(d=1.3,h=.2);
    }
    color("#233649") {
        translate([30,usb_y-4.5,top+9.6]) cube([9,9,1.5]);
        for(x=[23,71]) translate([x,74.5,top]) cube([20,6.6,5]);
        for(y=[57,90.7]) translate([124.6,y,top]) cube([10.5,6.6,5]);
        translate([114.8,102,top]) cube([10,5,18]);
        for(x=[130.1,141]) translate([x,108.65,top]) cylinder(d=5,h=11);
    }
    for(i=[0:11]) {
        color("#233649") translate([19.6+8*i,46.87,top]) cube([5.24,6.66,4]);
        color("Wheat") translate([24.77+8*i,61.25,top+1.5]) rotate([-90,0,0]) cylinder(d=2.5,h=6.3);
        color("LightSteelBlue") translate([24.77+8*i,29.58,top+3]) rotate([-90,0,0]) cylinder(d=4.8,h=13);
    }
}

// Standoffs and paired washers capture the edges of the unperforated board.
module booster() {
    color("#79b9d3") shelf();
    color("Ivory") for(p=supports) translate([p.x,p.y,tray]) cylinder(d=5.8,h=2);
    color("Ivory") for(p=clamps) translate([p.x,p.y,tray]) {
        translate([0,0,-tray-2]) cylinder(d=5.8,h=2);
        cylinder(d=6,h=5);
        for(z=[5,7.4]) translate([0,0,z]) cylinder(d=9,h=.8);
        translate([0,0,5.8]) cylinder(d=6,h=1.6);
        translate([0,0,8.2]) cylinder(d=6.3,h=2.4,$fn=6);
    }
    color("SteelBlue") translate([121,42.5,tray+5.8]) cube([30,45,1.6]);
    translate([0,0,tray+7.4]) {
        color("#233649") translate([131,57,0]) cube([15.5,15,13]);
        color("DarkOrange") translate([133,60,13]) cube([11.5,9,.5]);
        color("Silver") for(p=[[131.6,50,13.6],[133,82,8.3]])
            translate([p.x,p.y,0]) cylinder(d=p.z,h=13);
        color("Orange") for(y=[45,73]) translate([140,y,0]) cube([11,12,11]);
        color("Wheat") translate([121.8,62.5,0]) cube([4,5,4]);
    }
}

// Stand the lid behind the base to show the ribs and all three carrier screws.
module preview(gap=0,cover=false) {
    color("SlateGray") base();
    fixture();
    translate([0,0,carrier_z+gap]) booster();
    if(gap>0) color("#c0cdd8") translate([0,W+15,H+12]) rotate([90,0,0]) lid();
    if(cover) color("#c0cdd8") translate([0,W,H+lid_skin]) rotate([180,0,0]) lid();
}

if(part=="base") base();
else if(part=="lid") lid();
else if(part=="carrier") translate([-112.6,-R+3.3,0]) shelf();
else if(part=="gauge") translate([-1,-10,0]) gauge();
else if(part=="screw-test") screw_test();
else if(part=="open") preview();
else if(part=="closed") preview(0,true);
else if(part=="exploded") preview(55);
else assert(false,"Unknown part selector");
