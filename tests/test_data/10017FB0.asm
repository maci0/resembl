; ---- 10017FB0 ----
?_2757:
    sub esp, 516
    mov eax, dword [esp+208H]
    push ebx
    push ebp
    push esi
    lea eax, [eax+eax*2]
    push edi
    mov bl, 15
    lea eax, [eax+eax*4]
    lea ebp, [eax+eax*8]
    shl ebp, 2
    mov al, byte [?_5633+ebp]
    mov edi, dword [?_5634+ebp]
    lea esi, [?_5632+ebp]
    cmp al, bl
    mov dword [esp+10H], edi
    jz ?_2758
    mov byte [esi+8H], 0
    mov ax, word [?_5628]
    push esi
    mov word [esi+28H], ax
    call ?_2755
    add esp, 4
    mov byte [esi+2H], bl
?_2758: lea ecx, [esi+178H]
    push ecx
    call ?_2520
    mov ebx, dword [esp+220H]
    add esp, 4
    test ebx, ebx
    je ?_2763
    cmp word [esi], -1
    jz ?_2759
    dec dword [?_5531]
?_2759: mov edx, ?_5643
?_2760: mov eax, edx
    mov ecx, 8
?_2761: mov edi, dword [eax]
    cmp edi, dword [esi+4H]
    jnz ?_2762
    mov dword [eax], -1
?_2762: add eax, 4
    dec ecx
    jnz ?_2761
    add edx, 540
    cmp edx, ?_5659
    jl ?_2760
    mov ecx, 135
    xor eax, eax
    mov edi, esi
    rep stosd
    or eax, 0FFFFFFFFH
    mov word [esi], -1
    lea edi, [?_5643+ebp]
    mov ecx, 8
    mov dword [?_5634+ebp], eax
    cmp ebx, 1
    rep stosd
    jnz ?_2764
    mov edx, dword [esp+10H]
    lea eax, [esp+14H]
    push edx
    push ?_5434
    push eax
    call ?_3039
    add esp, 12
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 516
    ret
?_2763: push edi
    lea ecx, [esp+18H]
    push ?_5433
    push ecx
    call ?_3039
    add esp, 12
?_2764: pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 516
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
    nop
