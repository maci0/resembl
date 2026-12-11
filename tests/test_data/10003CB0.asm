; ---- 10003CB0 ----
?_0332:
    cmp byte [esi+5CH], 119
    jnz ?_0333
    push 4
    push esi
    call ?_0320
    add esp, 8
    test eax, eax
    jnz ?_0333
    mov eax, dword [esi+4CH]
    mov ecx, dword [esi+40H]
    push eax
    push ecx
    call ?_0334
    mov edx, dword [esi+8H]
    mov eax, dword [esi+40H]
    push edx
    push eax
    call ?_0334
    add esp, 16
?_0333: push esi
    call ?_0292
    add esp, 4
    pop esi
    ret
    nop
    nop
    nop
