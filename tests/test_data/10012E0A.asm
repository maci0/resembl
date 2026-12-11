; ---- 10012E0A ----
?_2140:
    mov eax, dword [?_5694]
    mov ecx, dword [?_5697]
    lea eax, [eax+eax*2]
    shl eax, 5
    push eax
    push ecx
    call ?_3300
    mov dword [?_5697], eax
    mov eax, dword [?_5694]
    add esp, 8
    xor ebx, ebx
    test eax, eax
    jle ?_2142
    xor esi, esi
?_2141: mov edx, dword [?_5697]
    push edi
    push 1
    push 64
    lea eax, [esi+edx]
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    jz ?_2139
    mov ecx, dword [?_5697]
    push edi
    push 1
    push 16
    lea edx, [esi+ecx+40H]
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    jz ?_2139
    mov eax, dword [?_5697]
    push edi
    push 1
    push 16
    lea ecx, [esi+eax+50H]
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2139
    mov eax, dword [?_5694]
    inc ebx
    add esi, 96
    cmp ebx, eax
    jl ?_2141
?_2142: pop edi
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
    nop
    nop
    nop
    nop
    nop
?_2143: push ebx
    push ebp
    push esi
    push edi
    mov edi, dword [esp+14H]
    mov esi, ?_5657
?_2144: push edi
    push 1
    lea eax, [esi-2H]
    push 2
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2152
    push edi
    push 1
    push 16
    push esi
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2152
    push edi
    push 1
    lea ecx, [esi+12H]
    push 4
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2152
    cmp dword [?_5338], 65580
    jl ?_2145
    push edi
    push 1
    lea edx, [esi+26H]
    push 4
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2152
?_2145: push edi
    push 1
    lea eax, [esi+1AH]
    push 4
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2152
    push edi
    push 1
    lea ecx, [esi+1EH]
    push 4
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2152
    push edi
    push 1
    lea edx, [esi+2AH]
    push 4
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2152
    push edi
    push 1
    lea eax, [esi+2EH]
    push 4
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2152
    push edi
    push 1
    lea ecx, [esi+32H]
    push 4
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2152
    push edi
    push 1
    lea edx, [esi+36H]
    push 4
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2152
    push edi
    push 1
    lea eax, [esi+3EH]
    push 4
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2152
    push edi
    push 1
    lea ecx, [esi+42H]
    push 4
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2152
    push edi
    push 1
    lea edx, [esi+46H]
    push 4
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2152
    push edi
    push 1
    lea eax, [esi+4AH]
    push 4
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2152
    push edi
    push 1
    lea ecx, [esi+4EH]
    push 4
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2152
    mov eax, dword [?_5338]
    cmp eax, 65556
    jl ?_2146
    push edi
    push 1
    lea edx, [esi+52H]
    push 4
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2152
    push edi
    push 1
    lea eax, [esi+56H]
    push 4
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2152
    push edi
    push 1
    lea ecx, [esi+5AH]
    push 4
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2152
    push edi
    push 1
    lea edx, [esi+3AH]
    push 4
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2152
    push edi
    push 1
    lea eax, [esi+62H]
    push 4
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2152
    push edi
    push 1
    lea ecx, [esi+66H]
    push 4
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2152
    push edi
    push 1
    lea edx, [esi+6AH]
    push 4
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2152
    mov eax, dword [?_5338]
?_2146: cmp eax, 65622
    jl ?_2147
    push edi
    push 1
    lea eax, [esi+5EH]
    push 4
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2152
    mov eax, dword [?_5338]
    jmp ?_2148
?_2147: mov dword [esi+5EH], 1065353216
?_2148: cmp eax, 65557
    jl ?_2150
    xor ebx, ebx
    cmp eax, 65606
    setge bl
    dec ebx
    xor ebp, ebp
    and ebx, 0FFFFFFFDH
    add ebx, 17
    test ebx, ebx
    jle ?_2150
    lea ecx, [esi+72H]
    mov dword [esp+14H], ecx
?_2149: mov edx, dword [esp+14H]
    push edi
    push 1
    push 1
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2152
    mov ecx, dword [esp+14H]
    inc ebp
    inc ecx
    cmp ebp, ebx
    mov dword [esp+14H], ecx
    jl ?_2149
?_2150: push edi
    push 1
    lea eax, [esi+86H]
    push 4
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2152
    push edi
    push 1
    lea ecx, [esi+8AH]
    push 16
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    jz ?_2152
    push edi
    push 1
    lea edx, [esi+9AH]
    push 12
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    jz ?_2152
    push edi
    push 1
    lea eax, [esi+0A6H]
    push 4
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    jz ?_2152
    cmp dword [?_5338], 65560
    jl ?_2151
    push edi
    push 1
    lea ecx, [esi+6EH]
    push 4
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    jz ?_2152
?_2151: add esi, 172
    cmp esi, ?_5664
    jl ?_2144
    pop edi
    pop esi
    pop ebp
    mov eax, 1
    pop ebx
    ret
