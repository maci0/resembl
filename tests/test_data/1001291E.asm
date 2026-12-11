; ---- 1001291E ----
?_2123:
    mov ecx, dword [esp+14H]
    xor eax, eax
    cmp ecx, eax
    mov dword [esp+10H], eax
    jle ?_2138
    mov dword [esp+20H], eax
    or ebp, 0FFFFFFFFH
?_2124: mov ecx, dword [?_5690]
    mov edx, dword [esp+20H]
    push edi
    push 1
    lea esi, [edx+ecx]
    push 1
    push esi
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2139
    push edi
    push 1
    lea eax, [esi+1H]
    push 4
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2139
    push edi
    push 1
    lea ecx, [esi+5H]
    push 32
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2139
    push edi
    push 1
    lea edx, [esi+25H]
    push 2
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2139
    push edi
    push 1
    lea eax, [esi+27H]
    push 2
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2139
    push edi
    push 1
    lea ecx, [esi+29H]
    push 2
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2139
    push edi
    push 1
    lea edx, [esi+2BH]
    push 4
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2139
    push edi
    push 1
    lea eax, [esi+2FH]
    push 1
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2139
    push edi
    push 1
    lea ecx, [esi+34H]
    push 1
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2139
    push edi
    push 1
    lea edx, [esi+35H]
    push 4
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2139
    push edi
    push 1
    lea eax, [esi+39H]
    push 4
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2139
    push edi
    push 1
    lea ecx, [esi+3DH]
    push 4
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2139
    push edi
    lea ebx, [esi+41H]
    push 1
    push 4
    push ebx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2139
    cmp dword [ebx], 4
    jle ?_2125
    mov dword [ebx], 2
?_2125: push edi
    push 1
    lea edx, [esi+45H]
    push 4
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2139
    cmp dword [?_5338], 65576
    jl ?_2126
    push edi
    push 1
    lea eax, [esi+49H]
    push 4
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2139
?_2126: cmp dword [?_5338], 65586
    jge ?_2127
    push edi
    push 1
    lea ecx, [esp+20H]
    push 4
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2139
?_2127: cmp dword [?_5338], 65623
    jl ?_2128
    push edi
    push 1
    lea edx, [esi+4DH]
    push 4
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2139
    push edi
    push 1
    lea eax, [esi+51H]
    push 4
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2139
    push edi
    push 1
    lea ecx, [esi+55H]
    push 4
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2139
?_2128: push edi
    push 1
    lea edx, [esi+5AH]
    push 2
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2139
    push edi
    push 1
    lea eax, [esi+5CH]
    push 1
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2139
    mov al, byte [esi]
    cmp al, 30
    jne ?_2130
    push ?_5344
    push 1536
    call ?_0640
    add esp, 8
    mov dword [esi+71H], eax
    xor ebx, ebx
?_2129: mov edx, dword [esi+71H]
    mov ecx, ebx
    push edi
    push 1
    add ecx, edx
    push 4
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2139
    mov edx, dword [esi+71H]
    push edi
    push 1
    push 4
    lea eax, [ebx+edx+4H]
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2139
    mov ecx, dword [esi+71H]
    push edi
    push 1
    push 1
    lea edx, [ebx+ecx+8H]
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2139
    mov eax, dword [esi+71H]
    push edi
    push 1
    push 1
    lea ecx, [ebx+eax+9H]
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2139
    mov edx, dword [esi+71H]
    push edi
    push 1
    push 2
    lea eax, [ebx+edx+0AH]
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2139
    mov ecx, dword [esi+71H]
    push edi
    push 1
    push 4
    lea edx, [ebx+ecx+10H]
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2139
    mov eax, dword [esi+71H]
    push edi
    push 1
    push 1
    lea ecx, [ebx+eax+0CH]
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2139
    mov edx, dword [esi+71H]
    push edi
    push 1
    push 1
    lea eax, [ebx+edx+0DH]
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2139
    mov ecx, dword [esi+71H]
    add ebx, 24
    cmp ebx, 1536
    mov dword [ebx+ecx-4H], 0
    jl ?_2129
    jmp ?_2135
?_2130: cmp al, 72
    je ?_2133
    cmp al, 73
    jz ?_2133
    cmp al, 74
    jz ?_2133
    cmp al, 75
    jz ?_2131
    cmp al, 76
    jz ?_2131
    cmp al, 77
    jz ?_2131
    push edi
    push 1
    lea edx, [esi+65H]
    push 48
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2139
    jmp ?_2135
?_2131: cmp dword [?_5338], 65609
    jl ?_2132
    push esi
    push edi
    call ?_1312
    add esp, 8
    test eax, eax
    je ?_2139
    jmp ?_2135
?_2132: push edi
    lea ebx, [esi+65H]
    push 1
    push 48
    push ebx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2139
    push ?_5343
    push 60
    call ?_0640
    mov dword [ebx], eax
    add esp, 8
    mov dword [eax], ebp
    jmp ?_2135
?_2133: cmp dword [?_5338], 65607
    jl ?_2134
    push esi
    push edi
    call ?_2066
    add esp, 8
    test eax, eax
    je ?_2139
    jmp ?_2135
?_2134: push edi
    lea ebx, [esi+65H]
    push 1
    push 48
    push ebx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2139
    push esi
    call ?_1936
    add esp, 4
    mov dword [ebx], eax
?_2135: cmp dword [?_5338], 65603
    jl ?_2136
    push edi
    push 1
    lea eax, [esi+99H]
    push 16
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    jz ?_2139
    jmp ?_2137
?_2136: lea eax, [esi+99H]
    xor ecx, ecx
    mov edx, eax
    mov dword [edx], ecx
    mov dword [edx+4H], ecx
    mov dword [edx+8H], ecx
    mov dword [edx+0CH], ecx
    mov ecx, dword [eax]
    or ecx, 01H
    mov dword [esi+0A5H], ebp
    mov dword [eax], ecx
?_2137: mov eax, dword [esp+10H]
    mov edx, dword [esp+20H]
    mov dword [esi+30H], 5000
    mov dword [esi+95H], ebp
    mov ecx, dword [esp+14H]
    inc eax
    add edx, 169
    cmp eax, ecx
    mov dword [esp+10H], eax
    mov dword [esp+20H], edx
    jl ?_2124
?_2138: push edi
    push 1
    push 4
    push ?_5694
    call ?_2085
    add esp, 16
    test eax, eax
    jnz ?_2140
?_2139: pop edi
    pop esi
    pop ebp
    xor eax, eax
    pop ebx
    add esp, 12
    ret
