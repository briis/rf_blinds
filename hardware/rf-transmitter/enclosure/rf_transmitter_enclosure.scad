// RF Transmitter enclosure: M5Stack Atom Lite + EBYTE E07-M1101D-SMA (CC1101)
//
// Parametric OpenSCAD model. Two printed parts: base and lid, joined by
// 4x M3 screws (M3x8 countersunk, self-tapping into the base bosses).
//
// - Atom Lite hangs in a pocket under the lid: button/RGB LED visible
//   through the lid window, header pins facing down into the box.
//   USB-C exits through a slot in the end wall next to it.
// - E07 is screwed component-side down onto 2 standoffs (2x M2.5x6
//   self-tapping) with its 2x4 pin header pointing up; the SMA connector goes
//   through a hole in the opposite end wall, so the antenna stands upright both
//   when the box lies flat and when it hangs on the wall (SMA end up).
// - Underside: 4 recesses for self-adhesive rubber feet, 2 keyhole slots
//   for wall mounting (screw head <= 7.5 mm, shank <= 4 mm).
//
// Render a part:  openscad -D 'part="base"' -o base.stl rf_transmitter_enclosure.scad
// part = "base" | "lid" | "assembly" | "print" (both parts laid out for printing)

part = "assembly";

/* [Box] */
wall        = 2.2;
floor_t     = 2.4;
lid_t       = 2.4;
corner_r    = 5.0;    // outer corner radius
inner_l     = 66;     // X: E07 end (SMA) -> Atom end (USB)
inner_w     = 42;     // Y
inner_h     = 32;     // room for Dupont plugs on both modules
clearance   = 0.3;    // fit clearance for modules

/* [M5Stack Atom Lite] */
atom_w      = 24.0;
atom_h      = 10.0;  // 24 x 24 x 10 mm
atom_window = 20.5;   // lid opening over the button/LED
atom_window_r = 3.0;
atom_pocket_wall = 1.6;
atom_fit    = 0.2;    // total play in the pocket (snug)
atom_drop   = 2.0;    // gap between lid and Atom top face, so the USB plug clears the lid
snap_w      = 10.0;   // width of the snap tongues
snap_slit   = 1.0;    // slit on each side of a tongue
snap_lip    = 0.6;    // how far the lip hooks under the Atom's bottom edge
snap_lip_h  = 1.2;    // lip height (bottom half chamfered as a lead-in)
usb_w       = 12.5;   // USB-C plug overmold clearance
usb_h       = 8.0;
usb_z_from_top = 3.5; // USB-C centre below the button face (USB-C sits above
                      // the Grove port, on the same edge, near the button face)

/* [EBYTE E07-M1101D-SMA] */
e07_l       = 30.0;   // PCB length (without SMA), datasheet 15 x 30 mm
e07_w       = 15.0;
e07_pcb_t   = 1.6;
e07_standoff = 3.5;   // PCB underside above floor (SMA flange hangs ~2.4 below)
sma_body_l  = 1.6;    // SMA flange between PCB edge and inner wall
sma_gap     = 0.3;    // so the flange doesn't bind against the wall
sma_hole_d  = 7.2;    // thread is 1/4"-36 (6.35 mm)
e07_hole_x  = 7.8;    // mounting holes: distance from the PCB's SMA edge
e07_hole_dy = 10.0;   // mounting holes: centre-to-centre across the board
e07_post_d  = 5.5;
e07_pilot_d = 2.1;    // for M2.5 self-tapping (use 1.7 for M2)
hdr_x       = [1.4, 4.0];  // 2x4 header columns: distance from the far PCB edge

/* [Wall mounting] */
keyhole_head_d  = 8.0;
keyhole_shank_w = 4.2;
keyhole_slot_l  = 8.0;
keyhole_spacing = 24;  // Y distance between the two keyholes
keyhole_x       = 46;  // X position of the head holes

/* [Feet] */
foot_d      = 9.0;
foot_depth  = 0.8;
foot_inset  = 8.0;

/* [Lid screws] */
boss_d      = 7.0;
pilot_d     = 2.6;
screw_d     = 3.4;
csk_d       = 6.6;

/* [Label] */
label       = "RF Blinds";
label_size  = 5.5;
label_depth = 0.6;

$fn = 64;

// ---- derived -------------------------------------------------------------
outer_l = inner_l + 2 * wall;
outer_w = inner_w + 2 * wall;
base_h  = floor_t + inner_h;
cy      = outer_w / 2;

atom_pocket = atom_w + atom_fit;
atom_cx = outer_l - wall - atom_pocket / 2;   // Atom edge against the USB wall
atom_cy = cy;

e07_x0  = wall + sma_gap + sma_body_l;        // PCB edge on the SMA side
sma_z   = floor_t + e07_standoff + e07_pcb_t / 2;

boss_off = wall + boss_d / 2 - 0.4;
boss_pos = [[boss_off, boss_off], [outer_l - boss_off, boss_off],
            [boss_off, outer_w - boss_off], [outer_l - boss_off, outer_w - boss_off]];

// ---- helpers -------------------------------------------------------------
module rounded_box(l, w, h, r) {
    hull() for (x = [r, l - r], y = [r, w - r])
        translate([x, y, 0]) cylinder(r = r, h = h);
}

module rounded_square(s, r, h) {
    translate([-s / 2, -s / 2, 0]) rounded_box(s, s, h, r);
}

// ---- base ----------------------------------------------------------------
module keyhole_cut() {
    // through the floor: head hole + shank slot towards -X (SMA end = up)
    translate([0, 0, -1]) cylinder(d = keyhole_head_d, h = floor_t + 2);
    translate([-keyhole_slot_l, -keyhole_shank_w / 2, -1])
        cube([keyhole_slot_l, keyhole_shank_w, floor_t + 2]);
    // head channel above the slot, inside the boss
    translate([-keyhole_slot_l, -keyhole_head_d / 2 - 0.2, floor_t])
        cube([keyhole_slot_l + keyhole_head_d / 2, keyhole_head_d + 0.4, 2.4]);
}

module keyhole_boss() {
    bl = keyhole_slot_l + keyhole_head_d + 4;
    bw = keyhole_head_d + 4;
    translate([-keyhole_slot_l - 2, -bw / 2, 0]) cube([bl, bw, floor_t + 3.6]);
}

module e07_posts() {
    for (sgn = [-1, 1])
        translate([e07_x0 + e07_hole_x, cy + sgn * e07_hole_dy / 2, floor_t - 0.01])
            cylinder(d = e07_post_d, h = e07_standoff + 0.01);
}

module e07_pilots() {
    for (sgn = [-1, 1])
        translate([e07_x0 + e07_hole_x, cy + sgn * e07_hole_dy / 2, floor_t - 1.5])
            cylinder(d = e07_pilot_d, h = e07_standoff + 2);
}

module base() {
    difference() {
        union() {
            difference() {
                rounded_box(outer_l, outer_w, base_h, corner_r);
                translate([wall, wall, floor_t])
                    rounded_box(inner_l, inner_w, base_h, corner_r - wall);
            }
            for (p = boss_pos) translate([p[0], p[1], 0]) cylinder(d = boss_d, h = base_h);
            for (s = [-1, 1]) translate([keyhole_x, cy + s * keyhole_spacing / 2, 0]) keyhole_boss();
            e07_posts();
        }
        e07_pilots();
        // lid screw pilots
        for (p = boss_pos) translate([p[0], p[1], base_h - 12]) cylinder(d = pilot_d, h = 13);
        // SMA hole
        translate([-1, cy, sma_z]) rotate([0, 90, 0]) cylinder(d = sma_hole_d, h = wall + 2);
        // USB-C slot, open to the top (the lid closes it)
        usb_zc = base_h - atom_drop - usb_z_from_top;
        translate([outer_l - wall - 1, atom_cy - usb_w / 2, usb_zc - usb_h / 2])
            cube([wall + 2, usb_w, base_h]);
        // keyholes
        for (s = [-1, 1]) translate([keyhole_x, cy + s * keyhole_spacing / 2, 0]) keyhole_cut();
        // rubber feet recesses
        for (x = [foot_inset, outer_l - foot_inset], y = [foot_inset, outer_w - foot_inset])
            translate([x, y, -0.01]) cylinder(d = foot_d, h = foot_depth);
    }
}

// ---- lid -----------------------------------------------------------------
// Snap tongues, drawn for the +Y pocket wall in Atom-centred coordinates and
// rotated onto the other walls.
module snap_slit_cut(sg, wz) {
    top = base_h - atom_drop - 2;    // tongue root
    translate([sg * (snap_w / 2 + snap_slit / 2) - snap_slit / 2, atom_pocket / 2 - 0.5, wz - 1])
        cube([snap_slit, atom_pocket_wall + 1, top - wz + 1]);
}

module snap_lip_shape(pz) {
    // flat top holds the Atom's bottom edge, sloped underside is the lead-in
    w = snap_w - 0.4;
    translate([-w / 2, 0, 0]) rotate([90, 0, 90]) linear_extrude(w)
        polygon([[atom_pocket / 2 + 0.01, pz], [atom_pocket / 2 - snap_lip, pz],
                 [atom_pocket / 2 + 0.01, pz - snap_lip_h]]);
}

// Modelled in place: underside at z = base_h.
module lid() {
    pocket_d = atom_drop + atom_h;   // walls cover the whole Atom
    pz = base_h - pocket_d;          // underside of the Atom
    wz = pz - snap_lip_h;            // walls reach below it to carry the lips
    difference() {
        union() {
            translate([0, 0, base_h]) rounded_box(outer_l, outer_w, lid_t, corner_r);
            translate([atom_cx, atom_cy, 0]) {
                // pocket walls (3 sides; the 4th is the box wall at +X)
                difference() {
                    translate([-atom_pocket / 2 - atom_pocket_wall, -atom_pocket / 2 - atom_pocket_wall, wz])
                        cube([atom_pocket + atom_pocket_wall + atom_fit,
                              atom_pocket + 2 * atom_pocket_wall, base_h - wz + 0.01]);
                    translate([-atom_pocket / 2, -atom_pocket / 2, wz - 1])
                        cube([atom_pocket + 5, atom_pocket, base_h - wz + 2]);
                    // slits that free the snap tongues
                    for (a = [0, 90, 180]) rotate([0, 0, a]) for (sg = [-1, 1])
                        snap_slit_cut(sg, wz);
                }
                // spacer frame around the window: the Atom's top edge rests on it
                translate([0, 0, base_h - atom_drop])
                    difference() {
                        rounded_square(atom_pocket - 0.01, 2.5, atom_drop + 0.01);
                        translate([0, 0, -1]) rounded_square(atom_window, atom_window_r, atom_drop + 2);
                    }
                // snap lips (−X, +Y, −Y sides)
                for (a = [0, 90, 180]) rotate([0, 0, a]) snap_lip_shape(pz);
            }
            // tab that closes the USB slot above the plug
            usb_top = base_h - atom_drop - usb_z_from_top + usb_h / 2;
            translate([outer_l - wall + 0.15, atom_cy - usb_w / 2 + 0.2, usb_top])
                cube([wall - 0.15, usb_w - 0.4, base_h - usb_top + 0.01]);
        }
        // window over the Atom's button/LED
        translate([atom_cx, atom_cy, base_h - 1]) rounded_square(atom_window, atom_window_r, lid_t + 2);
        // countersunk screw holes
        for (p = boss_pos) translate([p[0], p[1], base_h - 1]) {
            cylinder(d = screw_d, h = lid_t + 2);
            translate([0, 0, 1 + lid_t - (csk_d - screw_d) / 2])
                cylinder(d1 = screw_d, d2 = csk_d, h = (csk_d - screw_d) / 2 + 0.01);
        }
        // engraved label, centred between the screws and the Atom window
        translate([(boss_off + boss_d / 2 + atom_cx - atom_pocket / 2) / 2, cy, base_h + lid_t - label_depth])
            linear_extrude(label_depth + 1)
                text(label, size = label_size, halign = "center", valign = "center",
                     font = "Liberation Sans:style=Bold");
    }
}

// ---- dummies for the assembly view ----------------------------------------
module atom_dummy() {
    color("lightgray") translate([atom_cx - atom_w / 2, atom_cy - atom_w / 2, base_h - atom_drop - atom_h])
        rounded_box(atom_w, atom_w, atom_h, 3);
    color("white") translate([atom_cx, atom_cy, base_h - atom_drop - 0.5]) rounded_square(18, 3, 0.6);
}

module e07_dummy() {
    z0 = floor_t + e07_standoff;
    color("royalblue") difference() {
        translate([e07_x0, cy - e07_w / 2, z0]) cube([e07_l, e07_w, e07_pcb_t]);
        for (sgn = [-1, 1]) translate([e07_x0 + e07_hole_x, cy + sgn * e07_hole_dy / 2, z0 - 1])
            cylinder(d = 2.8, h = 4);
    }
    color("gold") {
        translate([e07_x0 - sma_body_l, cy - 3.2, sma_z - 3.2]) cube([sma_body_l, 6.4, 6.4]);
        translate([e07_x0 - sma_body_l - 9, cy, sma_z]) rotate([0, 90, 0]) cylinder(d = 6.35, h = 9);
    }
    color("black") translate([e07_x0 - sma_body_l - 9, cy, sma_z]) rotate([0, -90, 0]) cylinder(d = 9, h = 10); // antenna base
    // 2x4 header (pins up) with Dupont housings
    hx = e07_x0 + e07_l;
    color("black") translate([hx - 5.4, cy - 5.08, z0 + e07_pcb_t]) cube([5.08, 10.16, 2.5]);
    color("dimgray") translate([hx - 5.4, cy - 5.08, z0 + e07_pcb_t + 2.5]) cube([5.08, 10.16, 14]);
}

// ---- output ----------------------------------------------------------------
if (part == "base") base();
else if (part == "lid") translate([0, outer_w, base_h + lid_t]) rotate([180, 0, 0]) lid();
else if (part == "print") {
    base();
    translate([0, 2 * outer_w + 10, base_h + lid_t]) rotate([180, 0, 0]) lid();
}
else if (part == "section") {
    intersection() {
        union() { base(); color("orange", 0.85) lid(); atom_dummy(); e07_dummy(); }
        translate([-100, cy, -10]) cube([300, 100, 100]);
    }
}
else {
    color("steelblue") base();
    color("orange", 0.85) lid();
    atom_dummy();
    e07_dummy();
}
