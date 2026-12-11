; ---- 100180D0 ----
?_2765:
    push esi
    push edi
    xor esi, esi
?_2766: push 2
    push esi
    call ?_2757
    add esp, 8
    inc esi
    cmp esi, 768
    jl ?_2766
    mov edx, ?_5656
?_2767: mov ecx, 43
    xor eax, eax
    mov edi, edx
    add edx, 172
    rep stosd
    mov word [edx-0ACH], -1
    cmp edx, ?_5663
    jl ?_2767
    pop edi
    mov dword [?_5531], eax
    mov dword [?_5529], eax
    mov dword [?_5530], eax
    pop esi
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
    nop
    nop
    nop
    nop
    nop
?_2768: mov eax, dword [esp+4H]
    push eax
    call ?_2778
    add esp, 4
    cmp eax, 10
    jl ?_2769
    cmp eax, 14
    jg ?_2769
    xor eax, eax
    ret
