# vsync_cave.s - X-Blades JP: V-SYNC option in the Options menu.
# Linked at CAVE (zero tail of .text, 0x825fb820). Symbols from ld --defsym:
#   SETBOOL  0x8225efc0  DataBlock::setBool(blk r3, name r4, val r5)
#   GETBOOL  0x82263fd0  DataBlock::getBool(blk r3, name r4, def r5) -> r3
#   GETREAL  0x82264080  DataBlock::getReal(blk r3, name r4, def f1) -> f1
#   VSTR     0x820784f8  "vsync" (the string settings.blk video{} uses)
#   DEVPTR   0x82703168  D3D device pointer
# Present interval lives at device+0x351c (D3D SetRenderState_PresentInterval at 823e1450 stores
# there; the swap reads it each frame at 823f0598): 0 = wait for vblank, 0x80000000 = immediate.

        .text
        .globl _start
_start:

# cave1 at +0x00: replaces `bl SETBOOL` (hd_video) at 820e8bb4 in the global -> flat copy
# (game_get_settings and profile save). r29 = global graphics block, r30 = flat dest.
cave1:
        mflr    r0
        stw     r0, -8(r1)
        stwu    r1, -0x60(r1)
        bl      SETBOOL                 # the replaced call
        mr      r3, r29
        lis     r4, VSTR@ha
        addi    r4, r4, VSTR@l
        li      r5, 1
        bl      GETBOOL
        clrlwi  r5, r3, 24
        mr      r3, r30
        lis     r4, VSTR@ha
        addi    r4, r4, VSTR@l
        bl      SETBOOL
        addi    r1, r1, 0x60
        lwz     r0, -8(r1)
        mtlr    r0
        blr

# cave2 at +0x48: replaces `bl SETBOOL` (hd_video) at 820e8f7c in the flat -> global copy
# (game_set_settings and profile load). r31 = flat source, r30 = global graphics block.
cave2:
        mflr    r0
        stw     r0, -8(r1)
        stwu    r1, -0x60(r1)
        bl      SETBOOL                 # the replaced call
        mr      r3, r31
        lis     r4, VSTR@ha
        addi    r4, r4, VSTR@l
        li      r5, 1
        bl      GETBOOL
        clrlwi  r5, r3, 24
        mr      r3, r30
        lis     r4, VSTR@ha
        addi    r4, r4, VSTR@l
        bl      SETBOOL
        addi    r1, r1, 0x60
        lwz     r0, -8(r1)
        mtlr    r0
        blr

# cave3 at +0x90: replaces `bl GETREAL` (gamma) at 820e9190 in the settings apply function
# (modes 0 and 1; also runs after profile load). r30 = global graphics block. f1 must survive.
cave3:
        mflr    r0
        stw     r0, -8(r1)
        stwu    r1, -0x60(r1)
        bl      GETREAL                 # the replaced call
        stfd    f1, 0x50(r1)
        mr      r3, r30
        lis     r4, VSTR@ha
        addi    r4, r4, VSTR@l
        li      r5, 1
        bl      GETBOOL
        clrlwi  r3, r3, 24
        lis     r11, DEVPTR@ha
        lwz     r11, DEVPTR@l(r11)
        cmplwi  cr6, r11, 0
        beq     cr6, 1f
        li      r10, 0
        cmplwi  cr6, r3, 0
        bne     cr6, 2f
        lis     r10, 0x8000
2:      stw     r10, 0x351c(r11)
1:      lfd     f1, 0x50(r1)
        addi    r1, r1, 0x60
        lwz     r0, -8(r1)
        mtlr    r0
        blr
