; ---- 10017A9B ----
?_2709:
    lea ecx, [eax*8]
    add esi, eax
    sub ecx, eax
    lea ecx, [ecx+ecx*2]
    lea eax, [esi+ecx*8]
    pop esi
    ret
    nop
    nop
