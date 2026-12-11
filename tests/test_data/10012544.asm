; ---- 10012544 ----
?_2092:
    cmp dword [?_5338], 65576
    jl ?_2109
    push esi
    push 1
    lea eax, [edi+32H]
    push 14
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    jnz ?_2093
    pop edi
    pop esi
    pop ebp
    pop ebx
    pop ecx
    ret
?_2093: push esi
    push 1
    lea ecx, [edi+40H]
    push 16
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    jnz ?_2094
    pop edi
    pop esi
    pop ebp
    pop ebx
    pop ecx
    ret
?_2094: cmp dword [?_5338], 65620
    jl ?_2097
    push esi
    push 1
    lea edx, [edi+50H]
    push 16
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    jnz ?_2095
    pop edi
    pop esi
    pop ebp
    pop ebx
    pop ecx
    ret
?_2095: push esi
    push 1
    lea eax, [edi+63H]
    push 1
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    jnz ?_2096
    pop edi
    pop esi
    pop ebp
    pop ebx
    pop ecx
    ret
?_2096: push esi
    push 1
    lea ecx, [edi+64H]
    push 4
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    jnz ?_2097
    pop edi
    pop esi
    pop ebp
    pop ebx
    pop ecx
    ret
?_2097: push esi
    push 1
    lea edx, [edi+60H]
    push 1
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    jnz ?_2098
    pop edi
    pop esi
    pop ebp
    pop ebx
    pop ecx
    ret
?_2098: push esi
    push 1
    lea eax, [edi+61H]
    push 1
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    jnz ?_2099
    pop edi
    pop esi
    pop ebp
    pop ebx
    pop ecx
    ret
?_2099: push esi
    push 1
    lea ecx, [edi+62H]
    push 1
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    jnz ?_2100
    pop edi
    pop esi
    pop ebp
    pop ebx
    pop ecx
    ret
?_2100: push esi
    push 1
    lea edx, [edi+68H]
    push 4
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    jnz ?_2101
    pop edi
    pop esi
    pop ebp
    pop ebx
    pop ecx
    ret
?_2101: push esi
    push 1
    lea eax, [edi+6CH]
    push 1
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    jnz ?_2102
    pop edi
    pop esi
    pop ebp
    pop ebx
    pop ecx
    ret
?_2102: push esi
    push 1
    lea ecx, [edi+6DH]
    push 1
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    jnz ?_2103
    pop edi
    pop esi
    pop ebp
    pop ebx
    pop ecx
    ret
?_2103: cmp dword [?_5338], 65579
    jl ?_2105
    push esi
    push 1
    lea edx, [edi+70H]
    push 4
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    jnz ?_2104
    pop edi
    pop esi
    pop ebp
    pop ebx
    pop ecx
    ret
?_2104: push esi
    push 1
    lea eax, [edi+74H]
    push 4
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    jnz ?_2106
    pop edi
    pop esi
    pop ebp
    pop ebx
    pop ecx
    ret
?_2105: or eax, 0FFFFFFFFH
    mov dword [edi+70H], eax
    mov dword [edi+74H], eax
?_2106: cmp dword [?_5338], 65588
    jl ?_2108
    xor ebp, ebp
    lea ebx, [edi+78H]
?_2107: push esi
    push 1
    push 4
    push ebx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2114
    inc ebp
    add ebx, 4
    cmp ebp, 8
    jl ?_2107
    mov ebx, dword [esp+10H]
?_2108: push esi
    push 1
    push 57600
    push ebx
    call ?_2085
    add esp, 16
    test eax, eax
    jnz ?_2109
    pop edi
    pop esi
    pop ebp
    pop ebx
    pop ecx
    ret
?_2109: test ebx, ebx
    jz ?_2110
    push ebx
    call ?_0663
    add esp, 4
?_2110: mov eax, dword [?_5338]
    cmp eax, 65573
    jge ?_2111
    pop edi
    pop esi
    pop ebp
    xor eax, eax
    pop ebx
    pop ecx
    ret
?_2111: cmp eax, 65592
    jl ?_2112
    push esi
    push 1
    lea ecx, [edi+98H]
    push 4
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    jnz ?_2113
    pop edi
    pop esi
    pop ebp
    pop ebx
    pop ecx
    ret
?_2112: mov dword [edi+98H], 2
?_2113: cmp dword [?_5338], 65593
    jl ?_2115
    push esi
    push 1
    add edi, 156
    push 96
    push edi
    call ?_2085
    add esp, 16
    test eax, eax
    jnz ?_2116
?_2114: pop edi
    pop esi
    pop ebp
    xor eax, eax
    pop ebx
    pop ecx
    ret
?_2115: mov edx, dword [?_5339]
    add edi, 156
    mov dword [edi], edx
    mov eax, dword [?_5340]
    mov dword [edi+4H], eax
    mov cl, byte [?_5341]
    mov byte [edi+8H], cl
?_2116: pop edi
    pop esi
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
    nop
?_2117: push ecx
    push ebx
    push ebp
    push esi
    push edi
    call ?_2407
    mov edi, dword [esp+18H]
    lea eax, [esp+10H]
    push edi
    push 1
    push 4
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    jnz ?_2119
?_2118: pop edi
    pop esi
    pop ebp
    xor eax, eax
    pop ebx
    pop ecx
    ret
