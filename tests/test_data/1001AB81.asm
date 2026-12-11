; ---- 1001AB81 ----
?_3158:
    push ebp
    mov ebp, esp
    push -1
    push ?_4953
    push ?_3881
    mov eax, dword [fs:0H]
    push eax
    mov dword [fs:0H], esp
    sub esp, 24
    push ebx
    push esi
    push edi
    mov esi, dword [ebp+8H]
    test esi, esi
    je ?_3167
    mov eax, dword [?_5808]
    cmp eax, 3
    jnz ?_3161
    push 9
    call ?_3610
    pop ecx
    and dword [ebp-4H], 00H
    push esi
    call ?_3669
    pop ecx
    mov dword [ebp-1CH], eax
    test eax, eax
    jz ?_3159
    push esi
    push eax
    call ?_3673
    pop ecx
    pop ecx
?_3159: or dword [ebp-4H], 0FFFFFFFFH
    call ?_3160
    cmp dword [ebp-1CH], 0
    jmp ?_3163
?_3160: push 9
    call ?_3615
    pop ecx
    ret
?_3161: cmp eax, 2
    jnz ?_3165
    push 9
    call ?_3610
    pop ecx
    mov dword [ebp-4H], 1
    lea eax, [ebp-20H]
    push eax
    lea eax, [ebp-28H]
    push eax
    push esi
    call ?_3801
    add esp, 12
    mov dword [ebp-24H], eax
    test eax, eax
    jz ?_3162
    push eax
    push dword [ebp-20H]
    push dword [ebp-28H]
    call ?_3806
    add esp, 12
?_3162: or dword [ebp-4H], 0FFFFFFFFH
    call ?_3164
    cmp dword [ebp-24H], 0
?_3163: jnz ?_3167
    push dword [ebp+8H]
    jmp ?_3166
?_3164: push 9
    call ?_3615
    pop ecx
    ret
?_3165: push esi
?_3166: push 0
    push dword [?_5807]
    call near [imp_HeapFree]
?_3167: mov ecx, dword [ebp-10H]
    mov dword [fs:0H], ecx
    pop edi
    pop esi
    pop ebx
    leave
    ret
    int 3
    int 3
    int 3
    int 3
    int 3
    int 3
?_3168: push ecx
    cmp eax, 4096
    lea ecx, [esp+8H]
    jc ?_3170
?_3169: sub ecx, 4096
    sub eax, 4096
    test dword [ecx], eax
    cmp eax, 4096
    jnc ?_3169
?_3170: sub ecx, eax
    mov eax, esp
    test dword [ecx], eax
    mov esp, ecx
    mov ecx, dword [eax]
    mov eax, dword [eax+4H]
    push eax
    ret
