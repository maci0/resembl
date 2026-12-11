; ---- 10008880 ----
?_0866:
    mov edx, dword [esp+8H]
    mov ecx, dword [esp+4H]
    push esi
    xor eax, eax
?_0867: mov esi, ecx
    and esi, 01H
    or eax, esi
    shr ecx, 1
    shl eax, 1
    dec edx
    test edx, edx
    jg ?_0867
    shr eax, 1
    pop esi
    ret
    nop
