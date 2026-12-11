; ---- 100132BF ----
?_2158:
    cmp dword [?_5338], 65559
    jl ?_2160
    mov esi, ?_5550
?_2159: push edi
    push 1
    push 4
    push esi
    call ?_2085
    add esp, 16
    test eax, eax
    jz ?_2157
    add esi, 4
    cmp esi, ?_5551
    jl ?_2159
?_2160: mov eax, dword [esp+20H]
    mov dword [esp+14H], 0
    test eax, eax
    jle ?_2176
    mov ebp, 65598
?_2161: push edi
    push 1
    lea eax, [esp+18H]
    push 2
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    jz ?_2157
    mov ecx, dword [esp+10H]
    mov eax, ecx
    and eax, 0FFFFH
    lea eax, [eax+eax*2]
    lea eax, [eax+eax*4]
    lea edx, [eax+eax*8]
    lea esi, [?_5632+edx*4]
    mov word [esi], cx
    mov eax, dword [?_5338]
    cmp eax, ebp
    jl ?_2162
    push edi
    push 1
    lea eax, [esi+20CH]
    push 4
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    jmp ?_2163
?_2162: mov dword [esi+20CH], -1
?_2163: push edi
    push 1
    lea ecx, [esi+2H]
    push 1
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    push edi
    push 1
    lea edx, [esi+4H]
    push 4
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    push edi
    push 1
    lea eax, [esi+8H]
    push 1
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    push edi
    push 1
    lea ecx, [esi+9H]
    push 1
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    push edi
    push 1
    lea edx, [esi+0AH]
    push 2
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    push edi
    push 1
    lea eax, [esi+0CH]
    push 1
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    push edi
    push 1
    lea ecx, [esi+0DH]
    push 1
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    push edi
    push 1
    lea edx, [esi+10H]
    push 4
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    push edi
    push 1
    lea eax, [esi+14H]
    push 4
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    push edi
    push 1
    lea ecx, [esi+18H]
    push 4
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    push edi
    push 1
    lea edx, [esi+1CH]
    push 4
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    push edi
    push 1
    lea eax, [esi+20H]
    push 4
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    push edi
    push 1
    lea ecx, [esi+24H]
    push 4
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    cmp dword [?_5338], 65595
    jl ?_2164
    push edi
    push 1
    lea edx, [esi+28H]
    push 2
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    push edi
    push 1
    lea eax, [esi+2CH]
    push 4
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
?_2164: push edi
    push 1
    lea ecx, [esi+30H]
    push 16
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    cmp dword [?_5338], 65585
    jl ?_2165
    push edi
    push 1
    lea edx, [esi+40H]
    push 16
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
?_2165: push edi
    push 1
    lea eax, [esi+50H]
    push 2
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    push edi
    push 1
    lea ecx, [esi+54H]
    push 4
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    push edi
    push 1
    lea edx, [esi+58H]
    push 1
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    push edi
    push 1
    lea eax, [esi+5CH]
    push 32
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    cmp dword [?_5338], 65572
    jl ?_2166
    push edi
    push 1
    lea ecx, [esi+7CH]
    push 4
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
?_2166: push edi
    push 1
    lea edx, [esi+80H]
    push 5
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    push edi
    push 1
    lea eax, [esi+88H]
    push 168
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    push edi
    push 1
    lea ecx, [esi+164H]
    push 1
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    push edi
    push 1
    lea edx, [esi+165H]
    push 1
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    push edi
    push 1
    lea eax, [esi+166H]
    push 1
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    push edi
    push 1
    lea ecx, [esi+167H]
    push 1
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    push edi
    push 1
    lea edx, [esi+168H]
    push 1
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    push edi
    push 1
    lea eax, [esi+169H]
    push 1
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    push edi
    lea eax, [esi+16CH]
    push 1
    push 4
    push eax
    mov dword [eax], 0
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    push edi
    lea eax, [esi+170H]
    push 1
    push 4
    push eax
    mov dword [eax], 0
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    mov eax, dword [?_5338]
    push edi
    cmp eax, 65568
    push 1
    jl ?_2167
    lea ecx, [esi+174H]
    push 4
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    jmp ?_2168
?_2167: lea edx, [esi+174H]
    push 2
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
?_2168: push edi
    lea eax, [esi+17CH]
    push 1
    push 4
    push eax
    mov dword [eax], 0
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    push edi
    push 1
    lea eax, [esi+180H]
    push 1
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    push edi
    push 1
    lea ecx, [esi+18CH]
    push 4
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    push edi
    lea ebx, [esi+190H]
    push 1
    push 4
    push ebx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    cmp dword [?_5338], ebp
    jge ?_2169
    mov dword [ebx], 4
?_2169: push edi
    push 1
    lea edx, [esi+194H]
    push 4
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    push edi
    push 1
    lea eax, [esi+198H]
    push 4
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    push edi
    push 1
    lea ecx, [esi+19CH]
    push 4
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    push edi
    push 1
    lea edx, [esi+1A0H]
    push 4
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    push edi
    push 1
    lea eax, [esi+1A4H]
    push 4
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    push edi
    push 1
    lea ecx, [esi+1A8H]
    push 4
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    push edi
    push 1
    lea edx, [esi+1ACH]
    push 4
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    push edi
    push 1
    lea eax, [esi+1B0H]
    push 1
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    push edi
    push 1
    lea ecx, [esi+1B1H]
    push 1
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    push edi
    push 1
    lea edx, [esi+1B4H]
    push 16
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    push edi
    push 1
    lea eax, [esi+1C8H]
    push 4
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    cmp dword [?_5338], 65609
    jl ?_2170
    push edi
    push 1
    lea ecx, [esi+1CCH]
    push 4
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    jmp ?_2171
?_2170: mov dword [esi+1CCH], 0
?_2171: push edi
    push 1
    lea edx, [esi+1D0H]
    push 4
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    push edi
    push 1
    lea eax, [esi+1D4H]
    push 16
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    push edi
    push 1
    lea ecx, [esi+1E4H]
    push 4
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    push edi
    push 1
    lea edx, [esi+1E8H]
    push 4
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    push edi
    push 1
    lea eax, [esi+1ECH]
    push 4
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    cmp dword [?_5338], 65578
    jl ?_2172
    push edi
    push 1
    lea ecx, [esi+1F0H]
    push 4
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
?_2172: mov eax, dword [?_5338]
    mov ebx, 65569
    cmp eax, ebx
    jl ?_2173
    push edi
    push 1
    lea edx, [esi+1C5H]
    push 1
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
?_2173: push edi
    push 1
    lea eax, [esp+20H]
    push 4
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    mov ecx, dword [esp+18H]
    mov dword [esi+184H], ecx
    mov eax, dword [?_5338]
    cmp eax, ebx
    jl ?_2174
    push edi
    push 1
    lea edx, [esi+1F4H]
    push 24
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
?_2174: cmp dword [?_5338], 65590
    jl ?_2175
    push edi
    push 1
    lea eax, [esi+210H]
    push 4
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    push edi
    push 1
    lea ecx, [esi+214H]
    push 1
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    push edi
    push 1
    lea edx, [esi+215H]
    push 1
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    push edi
    push 1
    lea eax, [esi+216H]
    push 1
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    push edi
    push 1
    lea ecx, [esi+217H]
    push 1
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
    push edi
    push 1
    add esi, 536
    push 1
    push esi
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2157
?_2175: mov eax, dword [esp+14H]
    mov ecx, dword [esp+20H]
    inc eax
    cmp eax, ecx
    mov dword [esp+14H], eax
    jl ?_2161
?_2176: pop edi
    pop esi
    pop ebp
    mov eax, 1
    pop ebx
    add esp, 12
    ret
    nop
    nop
    nop
    nop
?_2177: push ecx
    mov eax, dword [?_5338]
    push ebx
    push ebp
    push esi
    mov esi, dword [esp+14H]
    cmp eax, 65608
    push edi
    mov dword [esp+10H], 62
    jl ?_2179
    push esi
    push 1
    lea eax, [esp+18H]
    push 4
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    jnz ?_2179
?_2178: pop edi
    pop esi
    pop ebp
    xor eax, eax
    pop ebx
    pop ecx
    ret
