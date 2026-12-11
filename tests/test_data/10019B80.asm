; ---- 10019B80 ----
?_2963:
    mov eax, dword [esp+4H]
    sub esp, 8
    push esi
    mov esi, dword [eax+6H]
    cmp esi, -1
    jz ?_2966
?_2964: lea ecx, [esp+4H]
    push esi
    lea edx, [esp+0CH]
    push ecx
    lea eax, [esp+18H]
    push edx
    push eax
    call ?_2425
    add esp, 16
    test eax, eax
    jz ?_2966
    mov eax, dword [esp+10H]
    test eax, eax
    jnz ?_2967
    mov eax, dword [esp+4H]
    test eax, eax
    jnz ?_2966
    mov eax, dword [esp+8H]
    test eax, eax
    jz ?_2965
    mov esi, dword [eax+6H]
?_2965: cmp esi, -1
    jnz ?_2964
?_2966: xor eax, eax
?_2967: pop esi
    add esp, 8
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
    nop
