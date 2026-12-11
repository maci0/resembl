; ---- 1001321D ----
?_2152:
    pop edi
    pop esi
    pop ebp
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
    nop
    nop
?_2153: sub esp, 12
    lea eax, [esp]
    push ebx
    push ebp
    push esi
    push edi
    mov edi, dword [esp+20H]
    push edi
    push 1
    push 2
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    jnz ?_2154
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 12
    ret
