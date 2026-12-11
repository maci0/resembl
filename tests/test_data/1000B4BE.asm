; ---- 1000B4BE ----
?_1182:
    pop esi
    mov eax, 1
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
?_1183: push ecx
    push ebx
    mov ebx, dword [esp+0CH]
    push ebp
    push esi
    mov eax, dword [ebx+7H]
    mov dword [esp+0CH], -1
    cmp eax, -1
    jz ?_1184
    push eax
    call ?_2817
    add esp, 4
    test eax, eax
    jnz ?_1184
    pop esi
    pop ebp
    pop ebx
    pop ecx
    ret
