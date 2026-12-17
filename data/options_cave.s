# options_cave.s - X-Blades JP: V-SYNC and SUBTITLE SIZE options (test 8; test 7 had V-SYNC only).
# Linked at CAVE (zero tail of .text, 0x825fb820; at most 0x1e0 bytes). Symbols from ld --defsym:
#   SETBOOL  0x8225efc0  DataBlock::setBool(blk r3, name r4, val r5)
#   GETBOOL  0x82263fd0  DataBlock::getBool(blk r3, name r4, def r5) -> r3
#   GETREAL  0x82264080  DataBlock::getReal(blk r3, name r4, def f1) -> f1
#   SETREAL  0x8225f1f0  DataBlock::setReal(blk r3, name r4, val f1)
#   GETBLK   0x82263c50  DataBlock::getBlockByName(blk r3, name r4) -> r3 (0 if none)
#   FONTID   0x821da1b0  font name r3 -> font id r3
#   VSTR     0x820784f8  "vsync"
#   GSTR     0x8204e74c  "graphics"
#   ROOTPTR  0x8268046c  pointer to the function that returns the settings root block
#                        (the settings apply function at 820e90c8 calls it the same way)
#   DEVPTR   0x82703168  D3D device pointer
# Present interval lives at device+0x351c: 0 = wait for vblank, 0x80000000 = immediate.
# "subsize" (real 0/1/2) sits in the graphics block next to vsync and in the flat Lua settings table.
# Entry points (cave1..cave4) are read from the linked symbols by the build script.
# Frames: every routine saves LR at entry r1 - 8 (= 0x58 of its 0x60 frame), so temporaries
# use 0x48..0x57 only.

        .text
        .globl _start
_start:

# cave1: replaces `bl SETBOOL` (hd_video) at 820e8bb4 in the global -> flat copy
# (game_get_settings, profile save). r29 = global graphics block, r30 = flat dest.
cave1:
        mflr    r0
        stw     r0, -8(r1)
        stwu    r1, -0x60(r1)
        bl      SETBOOL                 # the replaced call
        mr      r3, r29
        mr      r4, r30
        b       copy_tail

# cave2: replaces `bl SETBOOL` (hd_video) at 820e8f7c in the flat -> global copy
# (game_set_settings, profile load). r31 = flat source, r30 = global graphics block.
cave2:
        mflr    r0
        stw     r0, -8(r1)
        stwu    r1, -0x60(r1)
        bl      SETBOOL                 # the replaced call
        mr      r3, r31
        mr      r4, r30
# copy_tail (in cave1/cave2's frame): dst r4 gets src r3's vsync (default yes) and subsize (default 0)
copy_tail:
        stw     r3, 0x50(r1)
        stw     r4, 0x54(r1)
        lis     r4, VSTR@ha
        addi    r4, r4, VSTR@l
        li      r5, 1
        bl      GETBOOL
        clrlwi  r5, r3, 24
        lwz     r3, 0x54(r1)
        lis     r4, VSTR@ha
        addi    r4, r4, VSTR@l
        bl      SETBOOL
        lwz     r3, 0x50(r1)
        bl      get_subsize             # f1 = src.subsize, r4 = "subsize"
        lwz     r3, 0x54(r1)
        bl      SETREAL
        b       epilogue

# cave3: replaces `bl GETREAL` (gamma) at 820e9190 in the settings apply function.
# r30 = global graphics block. f1 must survive.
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
        b       epilogue

# cave4: replaces `bl FONTID` at 8235d3cc, where the video player turns the font name of
# video\*.sub.blk ("subtitle") into a font id. r3 = font name.
# subsize 1 -> "subtitle_l", 2 -> "subtitle_xl", anything else -> the name as given.
cave4:
        mflr    r0
        stw     r0, -8(r1)
        stwu    r1, -0x60(r1)
        stw     r3, 0x50(r1)
        lis     r11, ROOTPTR@ha
        lwz     r11, ROOTPTR@l(r11)
        mtctr   r11
        bctrl                           # r3 = settings root block
        cmplwi  cr6, r3, 0
        beq     cr6, 9f
        lis     r4, GSTR@ha
        addi    r4, r4, GSTR@l
        bl      GETBLK
        cmplwi  cr6, r3, 0
        beq     cr6, 9f
        bl      get_subsize             # f1 = subsize; r4 = "subsize", r4+8 = "subtitle_l", r4+19 = "subtitle_xl"
        fctiwz  f1, f1
        stfd    f1, 0x48(r1)
        lwz     r3, 0x4c(r1)
        cmpwi   cr6, r3, 1
        addi    r5, r4, 8
        beq     cr6, 8f
        cmpwi   cr6, r3, 2
        addi    r5, r4, 19
        bne     cr6, 9f
8:      stw     r5, 0x50(r1)
9:      lwz     r3, 0x50(r1)
        addi    r1, r1, 0x60
        lwz     r0, -8(r1)
        mtlr    r0
        b       FONTID

epilogue:
        addi    r1, r1, 0x60
        lwz     r0, -8(r1)
        mtlr    r0
        blr

# get_subsize(blk r3): f1 = blk.subsize (default 0.0); returns r4 = the string table below.
get_subsize:
        mflr    r0
        bl      3f
        .asciz  "subsize"
        .asciz  "subtitle_l"
        .asciz  "subtitle_xl"
        .align  2
3:      mflr    r4
        mtlr    r0
        stw     r0, -8(r1)
        stwu    r1, -0x60(r1)
        stw     r4, 0x50(r1)
        li      r11, 0
        stw     r11, 0x54(r1)
        lfs     f1, 0x54(r1)
        bl      GETREAL
        lwz     r4, 0x50(r1)
        b       epilogue
