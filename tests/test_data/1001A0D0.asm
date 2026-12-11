; ---- 1001A0D0 ----
?_3022:
    push esi
    mov esi, dword [esp+8H]
    test si, si
    jz ?_3023
    call ?_3297
    cdq
    and esi, 0FFFFH
    idiv esi
    pop esi
    mov eax, edx
    ret
