; ---- 100127FC ----
?_2119:
    mov eax, dword [esp+10H]
    xor ebp, ebp
    test eax, eax
    jle ?_2121
    xor ebx, ebx
?_2120: mov ecx, dword [?_5669]
    push edi
    push 1
    push 2
    lea esi, [ebx+ecx]
    push esi
    call ?_2085
    add esp, 16
    test eax, eax
    jz ?_2118
    push edi
    push 1
    lea edx, [esi+2H]
    push 4
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    jz ?_2118
    push edi
    push 1
    lea eax, [esi+6H]
    push 4
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    jz ?_2118
    push edi
    push 1
    lea ecx, [esi+0AH]
    push 4
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    jz ?_2118
    push edi
    push 1
    lea edx, [esi+0EH]
    push 4
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2118
    push edi
    push 1
    lea eax, [esi+12H]
    push 1
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2118
    push edi
    push 1
    lea ecx, [esi+13H]
    push 1
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2118
    push edi
    push 1
    add esi, 28
    push 31
    push esi
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2118
    mov eax, dword [esp+10H]
    inc ebp
    add ebx, 67
    cmp ebp, eax
    jl ?_2120
?_2121: pop edi
    pop esi
    mov dword [?_5539], eax
    pop ebp
    mov eax, 1
    pop ebx
    pop ecx
    ret
    nop
    nop
    nop
    nop
    nop
    nop
?_2122: sub esp, 12
    push ebx
    push ebp
    push esi
    push edi
    call ?_2404
    mov edi, dword [esp+20H]
    lea eax, [esp+14H]
    push edi
    push 1
    push 4
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    jnz ?_2123
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 12
    ret
