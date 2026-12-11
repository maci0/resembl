; ---- 10005D2C ----
?_0571:
    mov edx, dword [esp+1CH]
    mov eax, dword [esp+18H]
    push ebp
    mov ebp, dword [esp+18H]
    push esi
    lea ecx, [esp+10H]
    push ebx
    push ecx
    mov ecx, dword [esp+20H]
    push edx
    push ebp
    push eax
    push 0
    push 0
    push 19
    push 19
    push ecx
    call ?_0575
    mov esi, eax
    add esp, 40
    cmp esi, -3
    jnz ?_0572
    mov edx, dword [edi+28H]
    push ebx
    push edx
    mov dword [edi+18H], ?_5131
    call near [edi+24H]
    add esp, 8
    mov eax, esi
    pop esi
    pop ebp
    pop edi
    pop ebx
    pop ecx
    ret
