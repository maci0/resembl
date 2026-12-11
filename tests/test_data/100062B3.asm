; ---- 100062B3 ----
?_0618:
    mov edx, dword [esp+34H]
    mov eax, dword [esp+24H]
    mov ebp, dword [esp+18H]
    lea ecx, [esp+10H]
    push edi
    push ecx
    mov ecx, dword [esp+34H]
    push edx
    mov edx, dword [esp+2CH]
    push eax
    push ecx
    push ?_4890
    push ?_4889
    push 257
    push ebp
    push edx
    call ?_0575
    mov esi, eax
    add esp, 40
    test esi, esi
    jne ?_0625
    mov eax, dword [esp+24H]
    cmp dword [eax], 0
    je ?_0627
    mov edx, dword [esp+34H]
    mov eax, dword [esp+28H]
    lea ecx, [esp+10H]
    push edi
    push ecx
    mov ecx, dword [esp+38H]
    push edx
    mov edx, dword [esp+28H]
    push eax
    mov eax, dword [esp+30H]
    push ecx
    push ?_4892
    push ?_4891
    push esi
    lea ecx, [eax+ebp*4]
    push edx
    push ecx
    call ?_0575
    mov esi, eax
    add esp, 40
    test esi, esi
    jnz ?_0620
    mov edx, dword [esp+28H]
    cmp dword [edx], 0
    jnz ?_0619
    cmp ebp, 257
    ja ?_0623
?_0619: mov eax, dword [ebx+28H]
    push edi
    push eax
    call near [ebx+24H]
    add esp, 8
    xor eax, eax
    pop edi
    pop esi
    pop ebp
    pop ebx
    pop ecx
    ret
?_0620: cmp esi, -3
    jnz ?_0621
    mov ecx, dword [ebx+28H]
    push edi
    push ecx
    mov dword [ebx+18H], ?_5136
    call near [ebx+24H]
    add esp, 8
    mov eax, esi
    pop edi
    pop esi
    pop ebp
    pop ebx
    pop ecx
    ret
?_0621: cmp esi, -5
    jnz ?_0622
    mov ecx, dword [ebx+28H]
    push edi
    push ecx
    mov dword [ebx+18H], ?_5135
    mov esi, 4294967293
    call near [ebx+24H]
    add esp, 8
    mov eax, esi
    pop edi
    pop esi
    pop ebp
    pop ebx
    pop ecx
    ret
?_0622: cmp esi, -4
    jz ?_0624
?_0623: mov dword [ebx+18H], ?_5134
    mov esi, 4294967293
?_0624: mov ecx, dword [ebx+28H]
    push edi
    push ecx
    call near [ebx+24H]
    add esp, 8
    mov eax, esi
    pop edi
    pop esi
    pop ebp
    pop ebx
    pop ecx
    ret
?_0625: cmp esi, -3
    jnz ?_0626
    mov edx, dword [ebx+28H]
    push edi
    push edx
    mov dword [ebx+18H], ?_5133
    call near [ebx+24H]
    add esp, 8
    mov eax, esi
    pop edi
    pop esi
    pop ebp
    pop ebx
    pop ecx
    ret
?_0626: cmp esi, -4
    jz ?_0628
?_0627: mov dword [ebx+18H], ?_5132
    mov esi, 4294967293
?_0628: mov edx, dword [ebx+28H]
    push edi
    push edx
    call near [ebx+24H]
    add esp, 8
    mov eax, esi
    pop edi
    pop esi
    pop ebp
    pop ebx
    pop ecx
    ret
    nop
    nop
    nop
    nop
    nop
    nop
    nop
