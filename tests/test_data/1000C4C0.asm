; ---- 1000C4C0 ----
?_1311:
    pop edi
    pop esi
    xor eax, eax
    pop ebx
    ret
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
?_1312: sub esp, 60
    lea eax, [esp]
    push ebx
    push esi
    push edi
    mov edi, dword [esp+4CH]
    push edi
    push 1
    push 4
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    jnz ?_1313
    pop edi
    pop esi
    pop ebx
    add esp, 60
    ret
