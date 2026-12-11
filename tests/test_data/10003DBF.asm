; ---- 10003DBF ----
?_0343:
    mov ecx, dword [edi+28H]
    push 1440
    push 8
    push ecx
    call near [edi+20H]
    add esp, 12
    mov dword [esi+24H], eax
    test eax, eax
    jnz ?_0344
    mov edx, dword [edi+28H]
    push esi
    push edx
    call near [edi+24H]
    add esp, 8
    xor eax, eax
    pop edi
    pop esi
    pop ebx
    ret
