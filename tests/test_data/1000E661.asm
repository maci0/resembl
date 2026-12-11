; ---- 1000E661 ----
?_1600:
    mov ecx, dword [esi+10H]
    mov dword [eax+6H], ecx
    mov eax, dword [esp+18H]
    mov edx, dword [edi]
    mov dword [eax+3FH], edx
    mov eax, dword [esp+1CH]
    mov ecx, dword [esp+18H]
    test eax, eax
    mov dword [edi], ecx
    jz ?_1601
    mov byte [eax], 1
?_1601: pop edi
    pop esi
    xor eax, eax
    pop ebx
    add esp, 8
    ret
    nop
    nop
    nop
    nop
    nop
    nop
