; ---- 1001A2EB ----
?_3042:
    push esi
    mov esi, dword [esp+8H]
    push edi
    push esi
    call ?_3366
    push esi
    call ?_3043
    push esi
    mov edi, eax
    call ?_3370
    add esp, 12
    mov eax, edi
    pop edi
    pop esi
    ret
