; ---- 10008A60 ----
?_0879:
    mov eax, dword [esi+7CH]
    test eax, eax
    jz ?_0880
    push esi
    call ?_0899
    add esp, 4
?_0880: mov eax, dword [esi]
    push eax
    call ?_3029
    push esi
    call ?_3158
    add esp, 8
    xor eax, eax
    pop esi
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
?_0881: sub esp, 8
    mov eax, dword [esp+0CH]
    push ebx
    push ebp
    push esi
    test eax, eax
    push edi
    mov dword [esp+14H], 0
    mov dword [esp+10H], 0
    jnz ?_0882
    pop edi
    pop esi
    pop ebp
    mov eax, 4294967194
    pop ebx
    add esp, 8
    ret
