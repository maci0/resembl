; ---- 10003DE8 ----
?_0344:
    mov ebx, dword [esp+18H]
    mov eax, dword [edi+28H]
    push ebx
    push 1
    push eax
    call near [edi+20H]
    add esp, 12
    mov dword [esi+28H], eax
    test eax, eax
    jnz ?_0345
    mov ecx, dword [esi+24H]
    mov edx, dword [edi+28H]
    push ecx
    push edx
    call near [edi+24H]
    mov eax, dword [edi+28H]
    push esi
    push eax
    call near [edi+24H]
    add esp, 16
    xor eax, eax
    pop edi
    pop esi
    pop ebx
    ret
