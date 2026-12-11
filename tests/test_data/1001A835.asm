; ---- 1001A835 ----
?_3114:
    push ebp
    mov ebp, esp
    push -1
    push ?_4952
    push ?_3881
    mov eax, dword [fs:0H]
    push eax
    mov dword [fs:0H], esp
    sub esp, 12
    push ebx
    push esi
    push edi
    mov eax, dword [?_5808]
    cmp eax, 3
    jnz ?_3116
    mov esi, dword [ebp+8H]
    cmp esi, dword [?_5806]
    ja ?_3122
    push 9
    call ?_3610
    pop ecx
    and dword [ebp-4H], 00H
    push esi
    call ?_3697
    pop ecx
    mov dword [ebp-1CH], eax
    or dword [ebp-4H], 0FFFFFFFFH
    call ?_3115
    mov eax, dword [ebp-1CH]
    test eax, eax
    jz ?_3122
    jmp ?_3125
?_3115: push 9
    call ?_3615
    pop ecx
    ret
?_3116: cmp eax, 2
    jnz ?_3122
    mov eax, dword [ebp+8H]
    test eax, eax
    jz ?_3117
    lea esi, [eax+0FH]
    and esi, 0FFFFFFF0H
    jmp ?_3118
?_3117: push 16
    pop esi
?_3118: mov dword [ebp+8H], esi
    cmp esi, dword [?_5467]
    ja ?_3119
    push 9
    call ?_3610
    pop ecx
    mov dword [ebp-4H], 1
    mov eax, esi
    shr eax, 4
    push eax
    call ?_3808
    pop ecx
    mov dword [ebp-1CH], eax
    or dword [ebp-4H], 0FFFFFFFFH
    call ?_3121
    mov eax, dword [ebp-1CH]
    test eax, eax
    jnz ?_3125
?_3119: push esi
    jmp ?_3124
?_3120: mov esi, dword [ebp+8H]
?_3121: push 9
    call ?_3615
    pop ecx
    ret
?_3122: mov eax, dword [ebp+8H]
    test eax, eax
    jnz ?_3123
    push 1
    pop eax
?_3123: add eax, 15
    and al, 0FFFFFFF0H
    push eax
?_3124: push 0
    push dword [?_5807]
    call near [imp_HeapAlloc]
?_3125: mov ecx, dword [ebp-10H]
    mov dword [fs:0H], ecx
    pop edi
    pop esi
    pop ebx
    leave
    ret
